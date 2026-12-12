"""Operator-only reviewed PITR apply and data verification; no SSH/SSM or secret reads."""

import argparse
import datetime as dt
import html
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('recovery_plan_support', ROOT / 'scripts/recovery/plan_recovery.py')
planner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(planner)
lab, s1 = planner.lab, planner.s1
WORK = ROOT / '.local/recovery'


def seconds(end, start):
    parse = lambda x: dt.datetime.fromisoformat(x.replace('Z', '+00:00'))
    value = (parse(end) - parse(start)).total_seconds()
    lab.require(value >= 0, 'recovery_clock_or_timestamp_order_invalid')
    return value


def increment(counters, event):
    result = json.loads(json.dumps(counters))
    result[event]['registeredCount'] += 1
    result[event]['remaining'] -= 1
    return result


def reviewed():
    prep = lab.read_json(WORK / 'recovery-preparation.json')
    review = lab.read_json(WORK / 'plan-review.json')
    lab.require(review.get('all_checks_passed') and review['plan_sha256'] == prep['plan_sha256'], 'matching_reviewed_plan_required')
    for path, expected in ((WORK / 'recovery.tfplan', prep['plan_sha256']),
                           (WORK / prep['inputs_file'], prep['inputs_sha256']),
                           (WORK / 'backend.hcl', prep['backend_sha256'])):
        lab.require(s1.sha(path) == expected, 'reviewed_recovery_file_hash_changed')
    context = lab.read_json(WORK / 'context.json')
    inputs = lab.read_json(WORK / prep['inputs_file'])
    lab.require(inputs['source_config']['db_identifier'] == prep['source_db_identifier'] == context['connection']['asg_name']
                and inputs['name'] == prep['recovery_db_identifier'] != prep['source_db_identifier']
                and inputs['restore_time'] == prep['restore_time'], 'reviewed_restore_identity_mismatch')
    lab.require(os.environ.get('TF_WORKSPACE', 'default') == 'default', 'default_recovery_workspace_required')
    workspace = ROOT / planner.STACK / '.terraform/environment'
    lab.require(not workspace.exists() or workspace.read_text().strip() == 'default', 'default_recovery_workspace_required')
    return context, prep, inputs


def apply_plan():
    process = None
    record = {'started_at_utc': s1.stamp(), 'stages': {}, 'automatic_retry': False}
    try:
        with (WORK / 'recovery-apply.txt').open('x', encoding='utf-8') as log:
            process = subprocess.Popen(['terraform', '-chdir=' + planner.STACK, 'apply', '-input=false', '-no-color',
                                        '../../../../.local/recovery/recovery.tfplan'], cwd=ROOT,
                                       env=planner.environment(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            for raw in process.stdout:
                line = raw.decode('utf-8', errors='replace')
                log.write(line); log.flush(); print(line, end='', flush=True)
                for resource, key in (('aws_db_instance.restore', 'db_creation_complete_at_utc'), ('aws_instance.app', 'ec2_creation_complete_at_utc')):
                    if resource + ': Creation complete' in line:
                        record['stages'].setdefault(key, s1.stamp())
            process.wait()
    finally:
        if process and process.poll() is None:
            process.terminate(); process.wait(timeout=15)
        record.update({'finished_at_utc': s1.stamp(), 'exit_code': process.returncode if process else None})
        lab.write_new(WORK / 'apply-result.json', record)
    lab.require(record['exit_code'] == 0, 'recovery_apply_incomplete_do_not_repeat_apply_automatically')


def outputs(context, prep, inputs):
    raw = json.loads(lab.execute(['terraform', '-chdir=' + planner.STACK, 'output', '-json'], env=planner.environment()))
    values = {k: v['value'] for k, v in raw.items()}
    lab.require(values['source_db_identifier'] == prep['source_db_identifier']
                and values['recovery_db_identifier'] == prep['recovery_db_identifier']
                and values['restore_time'] == prep['restore_time']
                and values['recovery_service_url'] == context['connection']['base_url'] + ':8081'
                and values['recovery_db_address'] != context['connection']['db_host']
                and values['bootstrap_log_group'] == inputs['source_config']['log_groups']['bootstrap'], 'recovery_output_identity_mismatch')
    return values


def observe(context, out):
    connection = context['connection']
    db = s1.aws(connection, 'rds', 'describe-db-instances', '--db-instance-identifier', out['recovery_db_identifier'])['DBInstances']
    lab.require(len(db) == 1 and db[0]['Endpoint']['Address'] == out['recovery_db_address']
                and db[0]['StorageEncrypted'] and not db[0]['PubliclyAccessible'], 'recovery_db_runtime_mismatch')
    targets = s1.aws(connection, 'elbv2', 'describe-target-health', '--target-group-arn', out['recovery_target_group_arn'])['TargetHealthDescriptions']
    good = len(targets) == 1 and targets[0]['Target']['Id'] == out['recovery_instance_id'] and targets[0]['TargetHealth']['State'] == 'healthy'
    logs = s1.aws(connection, 'logs', 'get-log-events', '--log-group-name', out['bootstrap_log_group'],
                  '--log-stream-name', out['recovery_instance_id'], '--limit', '1000')['events']
    lab.require(not any('RECOVERY_AUDIT_FAILED:' in row['message'] for row in logs), 'recovery_boot_sql_audit_failed_check_saved_bootstrap_logs')
    audits = [json.loads(row['message'].split('RECOVERY_AUDIT=', 1)[1].strip()) for row in logs if 'RECOVERY_AUDIT=' in row['message']]
    if not (db[0]['DBInstanceStatus'] == 'available' and good and audits):
        return None
    return {'observed_at_utc': s1.stamp(), 'db_available': True, 'target_healthy': True, 'audit': audits[-1]}


def audit_checks(audit, context, prep, after):
    expected = sum(x['registeredCount'] for x in prep['expected_restored_counters'].values())
    ids = {x['id'] for x in audit['marker_rows']}
    return {'db_tls': audit['tls'] is True,
            'synthetic_users_restored': audit['cohort_users'] == context['dataset']['users'] + context['dataset']['admins']
                and audit['users_total'] >= context['dataset']['users'] + context['dataset']['admins'],
            'events_restored': audit['events_total'] == len(context['dataset']['events']),
            'registration_rows_restored': audit['registrations_total'] == expected == audit['counter_total'],
            'before_markers_present_after_marker_absent': ids == set(prep['expected_before_markers']) and after['registration_id'] not in ids,
            'no_counter_mismatch_overbooking_duplicates_or_orphans': all(audit[k] == 0 for k in ('counter_mismatches', 'capacity_exceeded', 'duplicate_pairs', 'orphan_rows'))}


def own_registration(context, index):
    client, _ = planner.login_user(context, index)
    code, body = client.request('GET', '/api/registrations/me?eventId=' + context['event_id'] + '&page=0&size=12')
    lab.require(code == 200 and body.get('success'), 'recovery_business_read_failed')
    data = body['data']
    lab.require(data['totalElements'] == len(data['items']), 'recovery_registration_page_truncated')
    return data['items']


def business_checks(context, prep, out, allow_write):
    recovered = {**context, 'connection': {**context['connection'], 'base_url': out['recovery_service_url']}}
    expected = prep['expected_restored_counters']; event = context['event_id']
    count = s1.counters(recovered['connection'], context['dataset'])
    write_intent = WORK / 'marker-write-intent.json'
    lab.require(count == expected or (write_intent.exists() and count == increment(expected, event)), 'restored_api_counter_baseline_mismatch')
    lab.require(not own_registration(recovered, 2002), 'post_point_marker_unexpectedly_restored')
    lab.require(allow_write or write_intent.exists(), 'write_probe_missing_use_verify_with_confirm_marker_write')
    write = planner.marker(recovered, 2003, 'write')
    restored_rows = own_registration(recovered, 2003)
    source_after = own_registration(context, 2002)
    request = urllib.request.Request(out['recovery_service_url'] + '/', headers={'Accept': 'text/html'})
    with urllib.request.build_opener(lab.NoRedirect()).open(request, timeout=10) as response:
        home_ok = response.status == 200 and 'text/html' in response.headers.get('Content-Type', '')
    checks = {'frontend_http_ok': home_ok,
              'restored_write_confirmed': len(restored_rows) == 1 and restored_rows[0]['id'] == write['registration_id']
                  and restored_rows[0]['eventId'] == event and restored_rows[0]['status'] == 'CONFIRMED',
              'recovery_write_not_in_source': not own_registration(context, 2003),
              'post_point_marker_stays_in_source': len(source_after) == 1
                  and source_after[0]['id'] == lab.read_json(WORK / 'marker-after.json')['registration_id'],
              'recovered_counters_after_write': s1.counters(recovered['connection'], context['dataset']) == increment(expected, event),
              'source_counters_preserved': s1.counters(context['connection'], context['dataset']) == increment(expected, event)}
    return checks


def save_result(result):
    suffix = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    path = WORK / ('verification-' + suffix + '.json')
    lab.write_new(path, result)
    rows = [('업무·정합성 검증', result['functional_checks_passed']), ('표식 기준 RPO (초)', result['rpo_marker_gap_seconds']),
            ('RPO 900초 목표 후보', result['targets']['rpo_within_900_seconds']), ('전체 업무 확인 RTO (초)', result['rto_seconds']),
            ('RTO 1800초 목표 후보', result['targets']['rto_within_1800_seconds']), ('전체 판정', result['all_checks_passed'])]
    rows += list(result['checks'].items())
    content = '<!doctype html><meta charset="utf-8"><title>PITR 복구 결과</title><style>body{font:17px system-ui;max-width:1050px;margin:40px auto;padding:20px;color:#172554}td,th{padding:10px;border-bottom:1px solid #cbd5e1;text-align:left}table{border-collapse:collapse;width:100%}h1{color:#2563eb}</style><h1>PITR 별도 DB 복구</h1><p>원본을 보존한 사전 계획 복구 실험. RTO는 시뮬레이션 장애 선언/apply 직전부터 업무 검증까지이며 계획 준비 시간은 별도다. RPO는 실제 복원 표식 시각 기준이며 목표 초과를 보존한다.</p><table><tr><th>항목</th><th>결과</th></tr>'
    content += ''.join('<tr><td>' + html.escape(str(k)) + '</td><td>' + html.escape(str(v)) + '</td></tr>' for k, v in rows) + '</table>'
    content += '<p>시작(UTC): ' + html.escape(result['incident_at_utc']) + '<br>업무 확인(UTC): ' + html.escape(result['verified_at_utc']) + '<br>최신 복원 표식(UTC): ' + html.escape(result['last_restored_marker_at_utc']) + '</p>'
    (WORK / 'backup-recovery-report.html').write_text(content, encoding='utf-8')
    print('FUNCTIONAL ' + ('PASS' if result['functional_checks_passed'] else 'FAIL')
          + '; RPO=' + str(result['rpo_marker_gap_seconds']) + 's; RTO=' + str(result['rto_seconds'])
          + 's; overall=' + str(result['all_checks_passed']) + '. Report: .local/recovery/backup-recovery-report.html', flush=True)


def verify(allow_write=False, wait_seconds=0):
    context, prep, inputs = reviewed()
    incident = lab.read_json(WORK / 'incident.json')
    lab.require(incident['plan_sha256'] == prep['plan_sha256'], 'incident_plan_mismatch')
    lab.require(lab.current_stack() == context['connection'], 'recovery_source_account_changed')
    out = outputs(context, prep, inputs)
    after = lab.read_json(WORK / 'marker-after.json')
    deadline = time.monotonic() + wait_seconds
    observed = None
    while True:
        try:
            observed = observe(context, out)
        except lab.DataError as exc:
            if str(exc) != 'aws_call_failed_private_diagnostics_suppressed':
                raise
            observed = None
        if observed:
            break
        if time.monotonic() >= deadline:
            lab.write_new(WORK / ('readiness-wait-' + str(time.time_ns()) + '.json'), {'checked_at_utc': s1.stamp(), 'ready': False, 'no_apply_retry': True})
            raise lab.DataError('recovery_not_ready_logs_or_target_pending_run_verify_later')
        print('WAIT: restored DB, ALB target and boot SQL audit; checking in 15s.', flush=True)
        time.sleep(15)
    lab.write_new(WORK / ('boot-observation-' + str(time.time_ns()) + '.json'), observed)
    checks = audit_checks(observed['audit'], context, prep, after)
    lab.require(all(checks.values()), 'restored_sql_audit_failed_private_observation_saved')
    checks.update(business_checks(context, prep, out, allow_write))
    done = s1.stamp()
    latest = max(observed['audit']['marker_rows'], key=lambda x: dt.datetime.fromisoformat(x['registered_at'].replace('Z', '+00:00')))['registered_at']
    rpo, rto = seconds(incident['incident_at_utc'], latest), seconds(done, incident['incident_at_utc'])
    targets = {'rpo_within_900_seconds': rpo <= 900, 'rto_within_1800_seconds': rto <= 1800}
    result = {'verified_at_utc': done, 'incident_at_utc': incident['incident_at_utc'], 'last_restored_marker_at_utc': latest,
              'restore_time': prep['restore_time'], 'rpo_marker_gap_seconds': rpo, 'rto_seconds': rto,
              'plan_prepared_at_utc': prep['prepared_at_utc'], 'plan_sha256': prep['plan_sha256'],
              'checks': checks, 'functional_checks_passed': all(checks.values()), 'targets': targets,
              'all_checks_passed': all(checks.values()) and all(targets.values()),
              'scope': 'Preplanned isolated PITR. Source retained. RTO includes provisioning, checks and manual delay; RPO uses actual restored marker. Goal candidates unchanged.'}
    save_result(result)
    print('Recovery URL: ' + out['recovery_service_url'], flush=True)
    return 0 if result['all_checks_passed'] else 2


def run():
    lab.require(not any((WORK / name).exists() for name in ('incident.json', 'recovery-apply.txt', 'apply-result.json')), 'recovery_attempt_exists_do_not_reapply_use_verify')
    context, prep, _ = reviewed()
    lab.require(lab.current_stack() == context['connection'], 'recovery_source_account_changed')
    expected = prep['expected_restored_counters']
    prior_after = (WORK / 'marker-after-intent.json').exists()
    count = s1.counters(context['connection'], context['dataset'])
    lab.require(count == expected or (prior_after and count == increment(expected, context['event_id'])), 'source_changed_before_restore')
    after = planner.marker(context, 2002, 'after')
    lab.require(seconds(after['registered_at_utc'], prep['restore_time']) > 0, 'after_marker_must_follow_fixed_restore_point')
    lab.require(s1.counters(context['connection'], context['dataset']) == increment(expected, context['event_id']), 'source_after_marker_counter_mismatch')
    incident = {'incident_at_utc': s1.stamp(), 'plan_sha256': prep['plan_sha256'], 'source_retained': True,
                'simulated_loss': True, 'automatic_apply_retry': False, 'preapproved_plan_scope': True}
    lab.write_new(WORK / 'incident.json', incident)
    print('RESTORE START: creating the reviewed separate RDS/app. Source remains running; no SSH/SSM. Logs saved locally.', flush=True)
    apply_plan()
    return verify(allow_write=True, wait_seconds=600)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    start = commands.add_parser('run')
    start.add_argument('--confirm-apply', action='store_true', required=True)
    start.add_argument('--confirm-marker-write', action='store_true', required=True)
    check = commands.add_parser('verify')
    check.add_argument('--confirm-marker-write', action='store_true')
    args = parser.parse_args()
    try:
        return run() if args.command == 'run' else verify(args.confirm_marker_write, wait_seconds=60)
    except KeyboardInterrupt:
        print('STOP: partial attempt preserved. Never automatically repeat apply or registration POST.', file=sys.stderr)
    except Exception as exc:
        print('STOP: ' + (str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__) + '; private diagnostics suppressed. Preserve results; no automatic retry.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
