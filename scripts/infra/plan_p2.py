"""Operator-run P2 plan. Read the existing cache token privately; never apply."""

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / '.local'
SPEC = importlib.util.spec_from_file_location('p2_lab_support', ROOT / 'scripts/data/prepare_lab_data.py')
lab = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lab)
INPUTS = ['lab.tfvars', 'lab.deployment.tfvars', 'lab.app-mode.tfvars', 'lab.p2.tfvars']


def child_environment(token):
    # Preserve credential configuration, but remove options that could change the
    # reviewed command or write secrets to Terraform debug logs.
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(('TF_LOG', 'TF_CLI_ARGS')) and key != 'TF_DATA_DIR'}
    env.update(TF_VAR_cache_auth_token=token, AWS_PAGER='', AWS_CLI_AUTO_PROMPT='off')
    return env


def cache_token(connection):
    response = lab.aws(connection['region'], 'secretsmanager', 'get-secret-value',
                       '--secret-id', connection['app_secret_arn'], '--version-stage', 'AWSCURRENT')
    secret = json.loads(response['SecretString'])
    token = secret.get('REDIS_PASSWORD')
    lab.require(isinstance(token, str) and re.fullmatch(r'[A-Za-z0-9!&#$^<>-]{16,128}', token),
                'existing_cache_token_format_incompatible_stop_before_plan')
    return token, response.get('VersionId')


def check_p4_pending_changes(connection):
    # Immediate application also includes existing pending changes. Do not silently
    # bring an unrelated earlier change forward when enabling the P4 experiment.
    db = lab.aws(connection['region'], 'rds', 'describe-db-instances',
                 '--db-instance-identifier', connection['asg_name'])['DBInstances']
    cache = lab.aws(connection['region'], 'elasticache', 'describe-replication-groups',
                    '--replication-group-id', connection['asg_name'])['ReplicationGroups']
    lab.require(len(db) == len(cache) == 1 and db[0]['DBInstanceStatus'] == 'available'
                and cache[0]['Status'] == 'available', 'p4_available_data_services_required')
    lab.require(not any(db[0].get('PendingModifiedValues', {}).values())
                and not any(cache[0].get('PendingModifiedValues', {}).values()),
                'p4_existing_pending_changes_review_required')


def plan(name, profile='P2', *, access_update=False):
    lab.require(profile in ('P2', 'P3', 'P4'), 'unsupported_plan_profile')
    lab.require(not access_update or profile == 'P4', 'access_update_requires_current_p4')
    slug = profile.lower()
    source_profile = profile if access_update else {'P2': 'P1', 'P3': 'P2', 'P4': 'P3'}[profile]
    inputs = INPUTS if profile == 'P2' else INPUTS[:-1] + ['lab.' + slug + '.tfvars']
    lab.require(bool(re.fullmatch(r'lab-' + slug + r'(?:-[a-z0-9]+)*', name)), 'invalid_local_plan_name')
    saved, log, record = [LOCAL / (name + suffix) for suffix in ('.tfplan', '-plan.txt', '-preparation.json')]
    lab.require(not any(path.exists() for path in (saved, log, record)), 'output_exists_use_a_new_name')
    for filename in inputs:
        contents = (LOCAL / filename).read_text(encoding='utf-8-sig')
        # Explicit var-files override TF_VAR, even when their value is null.
        lab.require(not re.search(r'(?m)^\s*cache_auth_token\s*=', contents), 'cache_token_must_not_be_in_input_files')
    override = (LOCAL / ('lab.' + slug + '.tfvars')).read_text(encoding='utf-8-sig')
    expression = r'\s*profile\s*=\s*"P2"\s*' if profile == 'P2' else (
        r'\s*profile\s*=\s*"' + profile + r'"\s+scaling_metric\s*=\s*"alb"\s+'
        r'requests_per_target_per_minute\s*=\s*3000\s*'
        + (r'apply_immediately\s*=\s*true\s*' if profile == 'P4' else ''))
    lab.require(re.fullmatch(expression, override), slug + '_reviewed_override_required')
    app_mode = (LOCAL / 'lab.app-mode.tfvars').read_text(encoding='utf-8-sig')
    lab.require(re.findall(r'(?m)^\s*([a-z_]+)\s*=', app_mode) == ['provision_only']
                and re.search(r'(?m)^\s*provision_only\s*=\s*false\s*(?:#[^\r\n]*)?$', app_mode),
                'app_mode_false_only_override_required')
    connection = lab.current_stack()
    env = {key: value for key, value in os.environ.items() if key != 'TF_DATA_DIR'}
    lab.require(lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-raw', 'profile'], env=env).strip() == source_profile,
                'current_' + source_profile.lower() + '_profile_required')
    baseline = None
    if not access_update:
        pattern = {'P2': 'P1-W1-200rps-*', 'P3': 'P2-GROWTH-*', 'P4': 'P3-GROWTH-*'}[profile]
        runs = list((LOCAL / 'load-tests').glob(pattern))
        lab.require(runs, 'comparison_baseline_missing')
        baseline = max(runs)
        phase = 'measurement' if profile == 'P2' else 'growth'
        verification = 'postcheck.json' if profile == 'P2' else 'verification.json'
        lab.require(lab.read_json(baseline / phase / 'result.json')['thresholds_passed']
                    and lab.read_json(baseline / phase / 'execution.json')['k6_exit_code'] == 0
                    and lab.read_json(baseline / verification)['all_checks_passed'], 'comparison_baseline_not_passed')
    if profile == 'P4':
        check_p4_pending_changes(connection)
    token, version = cache_token(connection)
    arguments = ['terraform', '-chdir=infra/terraform/environments/lab', 'plan', '-input=false', '-no-color']
    arguments += ['-var-file=../../../../.local/' + filename for filename in inputs]
    arguments += ['-out=../../../../.local/' + saved.name]
    print(profile + ' plan only: existing cache token passed privately in the child environment; no apply.', flush=True)
    process = None
    try:
        with log.open('x', encoding='utf-8') as output:
            process = subprocess.Popen(arguments, cwd=ROOT, env=child_environment(token), stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT)
            for raw in process.stdout:
                line = raw.decode('utf-8', errors='replace').replace(token, '[REDACTED]')
                output.write(line)
                output.flush()
                print(line, end='', flush=True)
            process.wait()
    except BaseException:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=15)
        raise
    lab.write_new(record, {'prepared_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                  'terraform_exit_code': process.returncode, 'profile': profile, 'previous_profile': source_profile, 'app_mode': True,
                  'secret_version_id': version, 'token_source': 'existing app secret REDIS_PASSWORD',
                  'secret_value_written_to_tfvars': False, 'saved_plan_contains_sensitive_token': True,
                  'inputs_sha256': {filename: hashlib.sha256((LOCAL / filename).read_bytes()).hexdigest() for filename in inputs},
                  'baseline': baseline.name if baseline else None, 'access_update': access_update,
                  'plan_sha256': hashlib.sha256(saved.read_bytes()).hexdigest() if saved.exists() else None,
                  'apply_executed': False})
    if process.returncode == 0:
        print(f'PLAN SAVED: .local/{saved.name}; log: .local/{log.name}. Review before apply.', flush=True)
    return process.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', default='lab-p2', help='New private output stem; use another name for a reviewed retry.')
    args = parser.parse_args()
    try:
        return plan(args.name)
    except KeyboardInterrupt:
        print('STOP: plan interrupted; partial private log preserved. No apply.', file=sys.stderr)
    except Exception as exc:
        label = str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__
        print('STOP: ' + label + '; secret data suppressed. No apply.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
