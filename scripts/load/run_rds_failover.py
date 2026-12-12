"""Operator-only RDS force-failover once, API read/write probes and reconciliation; no node access."""

import argparse
import base64
import datetime as dt
import http.cookiejar
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('rds_s1_support', ROOT / 'scripts/load/run_s1.py')
s1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s1)
w1, lab = s1.w1, s1.lab
SCRIPT = ROOT / 'tests/load/rds-failover-read.js'
DURATION, BASELINE, INTERVAL, USERS = 600, 60, 5, 120


def db_state(connection):
    rows = s1.aws(connection, 'rds', 'describe-db-instances',
                   '--db-instance-identifier', connection['asg_name'])['DBInstances']
    lab.require(len(rows) == 1 and rows[0]['Endpoint']['Address'] == connection['db_host'], 'unexpected_rds_target')
    row = rows[0]
    return {'at_utc': s1.stamp(), 'status': row['DBInstanceStatus'], 'multi_az': row['MultiAZ'],
            'az': row.get('AvailabilityZone'), 'secondary_az': row.get('SecondaryAvailabilityZone'),
            'pending': row.get('PendingModifiedValues', {})}


def applicants(admin, event):
    items, total = [], None
    for page in range(4):
        status, body = admin.request('GET', f'/api/admin/events/{event}/registrations?page={page}&size=50')
        lab.require(status == 200 and body.get('success'), 'applicant_audit_unavailable')
        data = body['data']
        total = data['totalElements'] if total is None else total
        lab.require(data['totalElements'] == total and total <= USERS, 'unexpected_applicant_count')
        items.extend(data['items'])
        if len(items) >= total:
            return items
    raise lab.DataError('applicant_audit_incomplete')


def admin_client(connection):
    auth = lab.read_json(w1.LOCAL / 'load-data/credentials.json')
    client = lab.Client(connection['base_url'])
    user = client.login(auth['admin_login'], auth['admin_password'])
    lab.require(user['role'] == 'ADMIN', 'synthetic_admin_required')
    return client


def prepare():
    connection = lab.current_stack()
    env = {k: v for k, v in os.environ.items() if k != 'TF_DATA_DIR'}
    lab.require(lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-raw', 'profile'], env=env).strip() == 'P4', 'p4_profile_required')
    state = db_state(connection)
    lab.require(state['status'] == 'available' and state['multi_az'] and not any(state['pending'].values()), 'rds_multiaz_available_without_pending_required')
    groups = s1.aws(connection, 'autoscaling', 'describe-auto-scaling-groups',
                    '--auto-scaling-group-names', connection['asg_name'])['AutoScalingGroups']
    lab.require(len(groups) == 1 and len(groups[0]['TargetGroupARNs']) == 1, 'p4_asg_missing')
    target = groups[0]['TargetGroupARNs'][0]
    apps = s1.snapshot(connection, target)
    lab.require(apps['min'] == apps['desired'] == 2 and apps['max'] == 4
                and len(apps['instances']) == 2
                and all(x['lifecycle'] == 'InService' and x['health'] == 'Healthy' for x in apps['instances'])
                and {x['id'] for x in apps['instances']} == {x['id'] for x in apps['targets'] if x['state'] == 'healthy'}, 'two_healthy_p4_apps_required')
    _, dataset = w1.dataset()
    settings = lab.read_json(w1.LOCAL / 'load-data/settings.json')
    lab.require(settings['connection'] == connection and settings['prefix'] == dataset['dataset'], 'dataset_target_mismatch')
    references = sorted((w1.LOCAL / 'load-tests').glob('P3-GROWTH-*'))
    lab.require(references and lab.read_json(references[-1] / 'verification.json')['all_checks_passed'], 'passed_p3_reference_required')
    initial = s1.counters(connection, dataset)
    lab.require(initial == lab.read_json(references[-1] / 'event-state-after.json'), 'p3_event_state_changed')
    event = dataset['events'][16]['id']
    lab.require(initial[event]['registeredCount'] == 0 and initial[event]['capacity'] >= USERS, 'untouched_event_slot_17_required')
    admin = admin_client(connection)
    lab.require(not applicants(admin, event), 'event_slot_17_has_existing_rows')
    credentials = lab.read_json(w1.LOCAL / 'load-data/users.json')[:USERS]
    lab.require(len(credentials) == USERS and len({x['loginId'] for x in credentials}) == USERS, 'distinct_synthetic_users_required')
    clients, ids = [], set()
    print('Preparing 120 synthetic login sessions; no registration or RDS fault yet.', flush=True)
    for number, item in enumerate(credentials, 1):
        lab.require(item['loginId'] == dataset['dataset'] + '_u' + str(number).zfill(5), 'synthetic_user_range_mismatch')
        client = lab.Client(connection['base_url'])
        user = client.login(item['loginId'], item['password'])
        lab.require(user['role'] == 'USER' and user['loginId'] == item['loginId'] and user['id'] not in ids, 'distinct_user_identity_required')
        ids.add(user['id'])
        jar = next(x.cookiejar for x in client.opener.handlers if isinstance(x, urllib.request.HTTPCookieProcessor))
        token = next(x.value for x in jar if x.name == 'EVENT_ACCESS_TOKEN').split('.')[1]
        claims = json.loads(base64.urlsafe_b64decode(token + '=' * (-len(token) % 4)))
        lab.require(claims['exp'] > time.time() + DURATION + 120, 'login_expiry_too_short_for_fault_window')
        clients.append(client)
        if number % 30 == 0:
            print(f'Prepared {number}/120 login sessions.', flush=True)
    lab.require(w1.K6.is_file() and 'v2.4.0' in lab.execute([str(w1.K6), 'version']), 'pinned_k6_2_4_0_required')
    return {'connection': connection, 'dataset': dataset, 'event_id': event, 'before_counters': initial,
            'before_db': state, 'before_apps': apps}, clients, admin, target


def request(client, method, path, payload=None):
    headers = {'Accept': 'application/json'}
    if payload is not None:
        headers.update({'Content-Type': 'application/json', client.csrf['headerName']: client.csrf['token']})
    body = None if payload is None else json.dumps(payload).encode()
    started = time.monotonic()
    try:
        with client.opener.open(urllib.request.Request(client.base + path, body, headers, method=method), timeout=2) as response:
            return response.status, json.loads(response.read(65536)), round((time.monotonic() - started) * 1000, 3)
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, None, round((time.monotonic() - started) * 1000, 3)
    except (OSError, ValueError, TimeoutError, urllib.error.URLError):
        return 0, None, round((time.monotonic() - started) * 1000, 3)


def send_fault(connection, folder, elapsed):
    intent = {'requested_at_utc': s1.stamp(), 'elapsed_seconds': elapsed, 'operation': 'rds_force_failover_once'}
    lab.write_new(folder / 'fault-intent.json', intent)
    try:
        s1.aws(connection, 'rds', 'reboot-db-instance', '--db-instance-identifier', connection['asg_name'], '--force-failover')
        acknowledged = True
    except Exception:
        acknowledged = False
    lab.write_new(folder / 'fault-command.json', {**intent, 'response_at_utc': s1.stamp(),
                  'acknowledged': acknowledged, 'no_retry': True})
    print('FAULT REQUESTED ONCE: observing recovery; no command or POST retry.', flush=True)


def recovery(probes, fault_elapsed):
    streak = []
    for row in probes:
        if row['elapsed_seconds'] < fault_elapsed:
            continue
        streak = streak + [row] if row['read_ok'] and row['write_ok'] else []
        if len(streak) == 10:
            return {'first_stable_pair_at_utc': streak[0].get('completed_at_utc', streak[0]['at_utc']),
                    'confirmed_at_utc': row.get('completed_at_utc', row['at_utc']),
                    'recovery_seconds': streak[0].get('completed_elapsed_seconds', streak[0]['elapsed_seconds']) - fault_elapsed,
                    'confirmation_seconds': row.get('completed_elapsed_seconds', row['elapsed_seconds']) - fault_elapsed}
    return None


def read_valid(status, body, event):
    data = (body or {}).get('data')
    return bool(status == 200 and body and body.get('success') and isinstance(data, dict)
                and data.get('eventId') == event and isinstance(data.get('registeredCount'), int)
                and 0 <= data['registeredCount'] <= data.get('capacity', -1)
                and data.get('remaining') == data['capacity'] - data['registeredCount'])


def write_valid(status, body, event):
    data = (body or {}).get('data')
    return bool(status == 201 and body and body.get('success') and isinstance(data, dict)
                and data.get('eventId') == event and data.get('status') == 'CONFIRMED')


def audit(rows, probes, tag, before_count, after_count):
    counts = {}
    unknown = 0
    for row in rows:
        marker = row['schoolName']
        if not marker.startswith('RDS-' + tag + '-'):
            unknown += 1
        counts[marker] = counts.get(marker, 0) + 1
    committed = [row['slot'] for row in probes if counts.get(f'RDS-{tag}-{row["slot"]:03}', 0) == 1]
    checks = {'no_duplicate_markers': all(value == 1 for value in counts.values()), 'no_unexpected_rows': unknown == 0,
              'counter_matches_rows': before_count + len(rows) == after_count,
              'every_201_preserved': all(row['slot'] in committed for row in probes if row['write_ok']),
              'all_rows_accounted': len(rows) == len(committed),
              'registration_ids_unique': len({row['registrationId'] for row in rows}) == len(rows)}
    return {'checks': checks, 'rows': len(rows), 'committed_slots': committed,
            'unconfirmed_http_but_committed': sum(not row['write_ok'] and row['slot'] in committed for row in probes)}


def verify(folder, admin=None):
    context = lab.read_json(folder / 'context.json')
    connection = context['connection']
    if admin is None:
        lab.require(lab.current_stack() == connection, 'saved_fault_target_mismatch')
        admin = admin_client(connection)
    probes = [json.loads(line) for line in (folder / 'probes.jsonl').read_text().splitlines() if line.strip()]
    intent = lab.read_json(folder / 'fault-intent.json') if (folder / 'fault-intent.json').exists() else None
    load = lab.read_json(folder / 'load/result.json') if (folder / 'load/result.json').exists() else None
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    result = {'checked_at_utc': s1.stamp(), 'recovery': recovery(probes, intent['elapsed_seconds']) if intent else None}
    baseline = [row for row in probes if row['elapsed_seconds'] < BASELINE]
    checks = {'fault_requested_once': intent is not None, 'baseline_read_write_ok': len(baseline) >= 10 and all(
        row['read_ok'] and row['write_ok'] for row in baseline),
        'load_generator_complete': bool(load and load['thresholds_passed']), 'read_write_recovered': result['recovery'] is not None}
    try:
        db = db_state(connection)
        events = s1.aws(connection, 'rds', 'describe-events', '--source-type', 'db-instance',
                         '--source-identifier', connection['asg_name'], '--start-time', intent['requested_at_utc'])['Events'] if intent else []
        lab.write_new(folder / ('rds-events-' + stamp + '.json'), events)
        result['after_db'] = db
        checks['rds_available_multiaz'] = db['status'] == 'available' and db['multi_az']
        checks['failover_completed_event'] = any('failover' in row['Message'].lower() and 'completed' in row['Message'].lower() for row in events)
        final = s1.counters(connection, context['dataset'])
        rows = applicants(admin, context['event_id'])
        audited = audit(rows, probes, context['tag'], context['before_counters'][context['event_id']]['registeredCount'], final[context['event_id']]['registeredCount'])
        checks.update(audited['checks'])
        checks['other_event_counters_unchanged'] = all(final[key] == value for key, value in context['before_counters'].items() if key != context['event_id'])
        lab.write_new(folder / ('event-state-after-' + stamp + '.json'), final)
        result['audit'] = audited
    except Exception:
        checks['postcheck_complete'] = False
    observed = lab.read_json(folder / 'observation.json')
    checks['aws_observation_complete'] = not observed['errors']
    checks['load_process_exit_zero'] = observed['load_codes'] == [0]
    states = [json.loads(line) for line in (folder / 'states.jsonl').read_text().splitlines() if line.strip()]
    checks['same_app_nodes_observed'] = bool(states) and all(
        {x['id'] for x in row['apps']['instances']} == {x['id'] for x in context['before_apps']['instances']} for row in states)
    result.update(checks=checks, all_checks_passed=all(checks.values()),
                  reference_180s_met=(result['recovery']['recovery_seconds'] <= 180 if result['recovery'] else None),
                  reference_goal_status='Unconfirmed 180-second candidate; not a pass/fail criterion.')
    lab.write_new(folder / ('verification-' + stamp + '.json'), result)
    circles = ''.join(f'<circle cx="{50+row["elapsed_seconds"]*1.5:.1f}" cy="{y}" r="3" fill="{"#16a34a" if row[key] else "#dc2626"}"/>'
                      for row in probes for key, y in [('read_ok', 70), ('write_ok', 140)])
    fault_x = 50 + (intent['elapsed_seconds'] if intent else BASELINE) * 1.5
    html = ('<!doctype html><meta charset="utf-8"><title>RDS failover</title><body style="font:18px sans-serif;margin:30px">'
            '<h1>P4 RDS 읽기·신청 회복</h1><p>녹색 성공 / 빨강 HTTP 미확인. 5초 간격·요청 시간에 따른 표본. 신청 자동 재시도 없음.</p>'
            f'<svg viewBox="0 0 1020 210"><text x="0" y="50">Read</text><text x="0" y="120">Write</text>{circles}'
            f'<path d="M{fault_x:.1f} 20V170" stroke="#111"/><text x="50" y="195">0s</text><text x="900" y="195">600s</text></svg>'
            f'<p>Recovery: {result["recovery"]}</p><p>All checks passed: {result["all_checks_passed"]}</p>'
            '<p>HTTP 미확인 신청도 커밋됐을 수 있으므로 verification의 API 정합성 대조와 함께 해석.</p></body>')
    (folder / ('recovery-' + stamp + '.html')).write_text(html, encoding='utf-8')
    print('VERIFIED: checks_passed=' + str(result['all_checks_passed']).lower() + '; ' + folder.name, flush=True)
    return 0 if result['all_checks_passed'] else 1


def run():
    lab.require(not list((w1.LOCAL / 'load-tests').glob('P4-RDS-FAILOVER-*/fault-intent.json')), 'rds_fault_already_requested_use_verify_no_repeat')
    context, clients, admin, target = prepare()
    context['tag'] = uuid.uuid4().hex[:10]
    context['duration_seconds'], context['baseline_seconds'], context['interval_seconds'] = DURATION, BASELINE, INTERVAL
    context['read_metric_scope'] = 'Uncached availability GET and one unique USER registration per pair; no POST retry. No direct SQL audit.'
    context.update(runner_sha256=s1.sha(Path(__file__)), load_js_sha256=s1.sha(SCRIPT),
                   shared_w1_js_sha256=s1.sha(w1.SCRIPT),
                   app_bundle_sha256=lab.read_json(w1.LOCAL / 'lab-release.json')['bundle_sha256'])
    folder = w1.LOCAL / 'load-tests' / ('P4-RDS-FAILOVER-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    folder.mkdir(parents=True)
    lab.write_new(folder / 'context.json', context)
    probes, errors, codes = [], [], []
    stop, cancel_load = threading.Event(), threading.Event()
    def load():
        try:
            codes.append(w1.phase(folder, 'load', DURATION, argparse.Namespace(rps=20), context['connection'], context['dataset'], script=SCRIPT, stop_event=cancel_load))
        except Exception:
            errors.append({'collector': 'k6_phase'})
    worker = threading.Thread(target=load, daemon=True)
    worker.start()
    ready_deadline = time.monotonic() + 30
    while time.monotonic() < ready_deadline:
        log = folder / 'load/console.log'
        if log.exists() and 'RDS_LOAD_READY_UTC=' in log.read_text(encoding='utf-8', errors='replace'):
            break
        if not worker.is_alive():
            raise lab.DataError('load_failed_before_fault_no_db_command_sent')
        time.sleep(.2)
    else:
        worker.join(timeout=DURATION + 15)
        raise lab.DataError('load_readiness_missing_no_db_command_sent')
    started = time.monotonic()
    lab.write_new(folder / 'measurement.json', {'started_at_utc': s1.stamp(), 'seconds': DURATION, 'probe_interval_seconds': INTERVAL})
    def fault():
        if not stop.wait(BASELINE):
            baseline = [row for row in probes if row['elapsed_seconds'] < BASELINE]
            if len(baseline) >= 10 and all(row['read_ok'] and row['write_ok'] for row in baseline) and worker.is_alive():
                try:
                    send_fault(context['connection'], folder, time.monotonic() - started)
                except Exception:
                    errors.append({'at_utc': s1.stamp(), 'collector': 'fault_intent_record'})
            else:
                print('STOP FAULT: baseline not healthy; no DB command sent.', flush=True)
    def observe():
        with (folder / 'states.jsonl').open('w', encoding='utf-8') as output:
            while not stop.is_set():
                try:
                    output.write(json.dumps({'db': db_state(context['connection']), 'apps': s1.snapshot(context['connection'], target)}) + '\n')
                    output.flush()
                except Exception:
                    errors.append({'at_utc': s1.stamp(), 'collector': 'rds_asg_alb'})
                stop.wait(30)
    fault_worker = threading.Thread(target=fault, daemon=True)
    observer = threading.Thread(target=observe, daemon=True)
    fault_worker.start(); observer.start()
    try:
        with (folder / 'probes.jsonl').open('w', encoding='utf-8') as output:
            for slot, client in enumerate(clients):
                stop.wait(max(0, started + slot * INTERVAL - time.monotonic()))
                if time.monotonic() - started >= DURATION:
                    break
                at, elapsed = s1.stamp(), time.monotonic() - started
                event = context['event_id']
                rs, rb, rtime = request(client, 'GET', f'/api/events/{event}/availability')
                ws, wb, wtime = request(client, 'POST', f'/api/events/{event}/registrations', {'schoolName': f'RDS-{context["tag"]}-{slot:03}'})
                read_ok = read_valid(rs, rb, event)
                write_ok = write_valid(ws, wb, event)
                row = {'slot': slot, 'at_utc': at, 'elapsed_seconds': elapsed, 'read_status': rs, 'read_ok': read_ok,
                       'write_status': ws, 'write_ok': write_ok, 'read_ms': rtime, 'write_ms': wtime,
                       'completed_at_utc': s1.stamp(), 'completed_elapsed_seconds': time.monotonic() - started}
                probes.append(row); output.write(json.dumps(row) + '\n'); output.flush()
                if slot % 6 == 0:
                    print(f'Probes={len(probes)}; read_failed={sum(not x["read_ok"] for x in probes)}; write_unconfirmed={sum(not x["write_ok"] for x in probes)}.', flush=True)
        stop.wait(max(0, started + DURATION - time.monotonic()))
    except BaseException:
        cancel_load.set()
        raise
    finally:
        stop.set(); fault_worker.join(timeout=20); observer.join(timeout=50); worker.join(timeout=30)
        if worker.is_alive():
            cancel_load.set(); worker.join(timeout=20)
        lab.write_new(folder / 'observation.json', {'ended_at_utc': s1.stamp(), 'errors': errors,
                      'load_codes': codes, 'read_write_pairs': len(probes), 'probe_interval_seconds': INTERVAL})
    return verify(folder, admin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    start = commands.add_parser('run')
    start.add_argument('--confirm-db-failover', action='store_true', required=True)
    start.add_argument('--confirm-write', action='store_true', required=True)
    commands.add_parser('verify')
    args = parser.parse_args()
    try:
        if args.command == 'run':
            return run()
        paths = sorted((w1.LOCAL / 'load-tests').glob('P4-RDS-FAILOVER-*'))
        lab.require(paths, 'rds_run_missing')
        return verify(paths[-1])
    except KeyboardInterrupt:
        print('STOP: interrupted; partial results preserved. No automatic recovery or fault retry.', file=sys.stderr)
    except Exception as exc:
        print('STOP: ' + (str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__) + '; private diagnostics suppressed.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
