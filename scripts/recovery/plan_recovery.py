"""Operator-only isolated PITR plan with a fresh marker; never apply or connect to nodes."""

import argparse
import base64
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('recovery_backup_support', ROOT / 'scripts/recovery/prepare_backup.py')
backup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(backup)
s1, w1, lab = backup.s1, backup.w1, backup.lab
WORK = ROOT / '.local/recovery'
STACK = 'infra/terraform/environments/recovery'


def environment():
    return {**{k: v for k, v in os.environ.items() if not k.startswith(('TF_LOG', 'TF_CLI_ARGS', 'TF_VAR_')) and k != 'TF_DATA_DIR'},
            'AWS_CLI_OUTPUT_ENCODING': 'UTF-8'}


def resources(module):
    result = {row['address']: row['values'] for row in module.get('resources', [])}
    for child in module.get('child_modules', []):
        result.update(resources(child))
    return result


def source_blueprint(state, context):
    rows = resources(state['values']['root_module'])
    db = rows['module.database.aws_db_instance.this']
    alb = rows['module.compute.aws_lb.this']
    asg = rows['module.compute.aws_autoscaling_group.this']
    lt = rows['module.compute.aws_launch_template.this']
    app_sg = rows['module.security.aws_security_group.app']
    connection = context['connection']
    lab.require(db['identifier'] == connection['asg_name'] and db['address'] == connection['db_host']
                and 'http://' + alb['dns_name'] == connection['base_url'], 'recovery_source_state_mismatch')
    script = base64.b64decode(lt['user_data']).decode('utf-8')
    runtime = re.search(r"cat > /etc/event-platform/runtime.json <<'RUNTIME'\r?\n(.*?)\r?\nRUNTIME", script, re.S)
    bundle = re.search(r"aws s3 cp 's3://([^/]+)/([^']+)'", script)
    checksum = re.search(r"echo '([0-9a-f]{64})  /opt/event-platform/bundle.tar.gz'", script)
    lab.require(runtime and bundle and checksum, 'source_runtime_or_bundle_contract_changed')
    config = json.loads(runtime.group(1))
    lab.require(config['app_secret_arn'] == connection['app_secret_arn'] and config['db_host'] == connection['db_host']
                and checksum.group(1) == context['app_bundle_sha256'], 'source_app_contract_changed')
    cidrs = sorted({value['cidr_ipv4'] for key, value in rows.items()
                    if key.startswith('module.security.aws_vpc_security_group_ingress_rule.http[')
                    and value.get('security_group_id') in alb['security_groups'] and value.get('from_port') == 80})
    lab.require(cidrs and all(ipaddress.ip_network(x).version == 4 and ipaddress.ip_network(x).prefixlen == 32 for x in cidrs), 'reviewed_recovery_ipv4_allowlist_required')
    return {'account_id': connection['account'], 'vpc_id': app_sg['vpc_id'], 'app_subnet_id': sorted(asg['vpc_zone_identifier'])[0],
            'app_sg_id': app_sg['id'], 'db_sg_ids': db['vpc_security_group_ids'], 'db_subnet_group': db['db_subnet_group_name'],
            'db_parameter_group': db['parameter_group_name'], 'db_identifier': db['identifier'], 'db_class': db['instance_class'],
            'db_engine': db['engine_version'], 'storage_size': db['allocated_storage'], 'kms_key_arn': db['kms_key_id'],
            'ami_id': lt['image_id'], 'instance_type': lt['instance_type'], 'instance_profile': lt['iam_instance_profile'][0]['name'],
            'alb_arn': alb['arn'], 'alb_sg_id': alb['security_groups'][0], 'alb_dns': alb['dns_name'], 'allowed_cidrs': cidrs,
            'app_secret_arn': connection['app_secret_arn'], 'artifact_bucket': bundle.group(1), 'bundle_key': bundle.group(2),
            'bundle_sha256': checksum.group(1), 'log_groups': config['log_groups']}


def backend_config(raw, tag):
    values = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        match = re.fullmatch(r'(bucket|key|region|kms_key_id|encrypt|use_lockfile)\s*=\s*(.+)', line)
        lab.require(match is not None, 'backend_contains_unreviewed_fields')
        values[match.group(1)] = json.loads(match.group(2))
    lab.require(values.get('encrypt') is True and values.get('use_lockfile') is True
                and values.get('region') == 'ap-northeast-2' and values.get('bucket') and values.get('key')
                and re.fullmatch('[0-9a-f]{10}', tag), 'encrypted_locked_source_backend_required')
    key = 'recovery/' + tag + '/terraform.tfstate'
    lab.require(key != values['key'], 'recovery_backend_must_differ_from_lab')
    values['key'] = key
    return '\n'.join(f'{k} = {json.dumps(v)}' for k, v in values.items()) + '\n'


def login_user(context, index):
    item = lab.read_json(w1.LOCAL / 'load-data/users.json')[index]
    lab.require(item['loginId'] == context['dataset']['dataset'] + '_u' + str(index + 1).zfill(5), 'synthetic_recovery_user_required')
    client = lab.Client(context['connection']['base_url'])
    user = client.login(item['loginId'], item['password'])
    lab.require(user['role'] == 'USER' and user['loginId'] == item['loginId'], 'recovery_user_identity_mismatch')
    return client, user['id']


def marker(context, index, label):
    path = WORK / ('marker-' + label + '.json')
    if path.exists():
        return lab.read_json(path)
    client, user_id = login_user(context, index)
    event, tag = context['event_id'], context['tag']
    intent = WORK / ('marker-' + label + '-intent.json')
    if not intent.exists():
        lab.write_new(intent, {'requested_at_utc': s1.stamp(), 'user_id': user_id, 'event_id': event, 'no_automatic_post_retry': True})
        try:
            client.request('POST', f'/api/events/{event}/registrations', {'schoolName': f'PITR-{tag}-{label}'})
        except Exception:
            pass
    code, body = client.request('GET', f'/api/registrations/me?eventId={event}&page=0&size=12')
    data = body['data']
    lab.require(code == 200 and body.get('success') and data['totalElements'] == len(data['items']) == 1, 'recovery_marker_unconfirmed_no_post_retry')
    row = data['items'][0]
    lab.require(row['schoolName'] == f'PITR-{tag}-{label}' and row['eventId'] == event and row['status'] == 'CONFIRMED', 'recovery_marker_identity_mismatch')
    result = {'registration_id': row['id'], 'user_id': user_id, 'event_id': event,
              'registered_at_utc': row['registeredAt'], 'confirmed_at_utc': s1.stamp()}
    lab.write_new(path, result)
    return result


def run_terraform(arguments, log):
    process = None
    try:
        with log.open('x', encoding='utf-8') as output:
            process = subprocess.Popen(['terraform', '-chdir=' + STACK, *arguments], cwd=ROOT, env=environment(),
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            for raw in process.stdout:
                line = raw.decode('utf-8', errors='replace')
                output.write(line); output.flush(); print(line, end='', flush=True)
            process.wait()
    except BaseException:
        if process and process.poll() is None:
            process.terminate(); process.wait(timeout=15)
        raise
    lab.require(process.returncode == 0, 'recovery_terraform_command_failed_private_log_saved')


def plan(name):
    lab.require(re.fullmatch(r'recovery(?:-[a-z0-9]+)*', name), 'invalid_recovery_plan_name')
    saved, log, record = [WORK / (name + suffix) for suffix in ('.tfplan', '-plan.txt', '-preparation.json')]
    lab.require(not any(x.exists() for x in (saved, log, record, WORK / ('inputs-' + name + '.tfvars.json'),
                                           WORK / ('init-' + name + '.txt'))), 'recovery_output_exists_use_new_name')
    lab.require(not (WORK / 'incident.json').exists(), 'recovery_trial_already_started_use_verification')
    context = lab.read_json(WORK / 'context.json')
    first = lab.read_json(WORK / 'marker-before.json')
    lab.require(lab.current_stack() == context['connection'], 'recovery_saved_source_mismatch')
    env = environment()
    lab.require(lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-raw', 'profile'], env=env).strip() == 'P4', 'p4_source_required')
    print('Preparing one fresh marker so later RPO uses recent confirmed business data. No resources created.', flush=True)
    fresh = marker(context, 2001, 'plan')
    point = None
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        source_status = backup.backup_state(context['connection'])
        if backup.covers_marker(source_status['latest_restorable_time'], fresh['confirmed_at_utc']):
            point = source_status['latest_restorable_time']; break
        print('WAIT: backup logs covering the fresh marker; checking again in 30s.', flush=True)
        time.sleep(30)
    lab.require(point, 'fresh_marker_backup_not_ready_retry_plan_without_reposting')
    state = json.loads(lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'show', '-json'], env=env))
    blueprint = source_blueprint(state, context)
    existing = s1.aws(context['connection'], 'elbv2', 'describe-listeners', '--load-balancer-arn', blueprint['alb_arn'])['Listeners']
    lab.require(not any(x['Port'] == 8081 for x in existing), 'recovery_listener_port_already_used')
    expected = json.loads(json.dumps(context['before_counters']))
    expected[context['event_id']]['registeredCount'] += 2
    expected[context['event_id']]['remaining'] -= 2
    lab.require(s1.counters(context['connection'], context['dataset']) == expected, 'source_changed_outside_two_backup_markers')
    inputs = {'name': blueprint['db_identifier'] + '-restore-' + context['tag'], 'restore_time': point,
              'event_id': context['event_id'], 'dataset_prefix': context['dataset']['dataset'], 'source_config': blueprint}
    input_path = WORK / ('inputs-' + name + '.tfvars.json')
    lab.write_new(input_path, inputs)
    backend = WORK / 'backend.hcl'
    backend_text = backend_config((w1.LOCAL / 'lab.backend.hcl').read_text(encoding='utf-8-sig'), context['tag'])
    if backend.exists():
        lab.require(backend.read_text(encoding='utf-8-sig') == backend_text, 'existing_recovery_backend_mismatch')
    else:
        with backend.open('x', encoding='utf-8') as output: output.write(backend_text)
    run_terraform(['init', '-reconfigure', '-input=false', '-lockfile=readonly', '-no-color',
                   '-backend-config=../../../../.local/recovery/backend.hcl'], WORK / ('init-' + name + '.txt'))
    run_terraform(['plan', '-input=false', '-no-color', '-var-file=../../../../.local/recovery/' + input_path.name,
                   '-out=../../../../.local/recovery/' + saved.name], log)
    lab.write_new(record, {'prepared_at_utc': s1.stamp(), 'restore_time': point, 'source_db_identifier': blueprint['db_identifier'],
                  'recovery_db_identifier': inputs['name'], 'expected_before_markers': [first['registration_id'], fresh['registration_id']],
                  'latest_marker_confirmed_at_utc': fresh['confirmed_at_utc'], 'expected_restored_counters': expected,
                  'inputs_file': input_path.name, 'inputs_sha256': s1.sha(input_path), 'backend_sha256': s1.sha(backend),
                  'plan_sha256': s1.sha(saved), 'app_bundle_sha256': blueprint['bundle_sha256'], 'apply_executed': False,
                  'trial_scope': 'Preapproved recovery plan. Incident/RTO begins only when operator starts the reviewed apply.'})
    print('PLAN SAVED: .local/recovery/' + saved.name + '; review before any apply.', flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', default='recovery')
    parser.add_argument('--confirm-marker-write', action='store_true', required=True)
    args = parser.parse_args()
    try:
        return plan(args.name)
    except KeyboardInterrupt:
        print('STOP: partial preparation retained; no automatic POST retry.', file=sys.stderr)
    except Exception as exc:
        print('STOP: ' + (str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__) + '; private diagnostics suppressed. No apply.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
