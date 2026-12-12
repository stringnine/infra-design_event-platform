"""Operator-only Valkey test-failover once; public reads and AWS observations, no node access."""

import argparse
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('cache_fault_rds_support', ROOT / 'scripts/load/run_rds_failover.py')
rds = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(rds)
s1, w1, lab = rds.s1, rds.w1, rds.lab
SCRIPT = ROOT / 'tests/load/cache-failover-read.js'
DURATION, BASELINE = 600, 60


def cache_state(connection):
    rows = s1.aws(connection, 'elasticache', 'describe-replication-groups',
                   '--replication-group-id', connection['asg_name'])['ReplicationGroups']
    lab.require(len(rows) == 1 and len(rows[0]['NodeGroups']) == 1, 'single_cache_node_group_required')
    row, group = rows[0], rows[0]['NodeGroups'][0]
    members = [{'id': x['CacheClusterId'], 'role': x.get('CurrentRole', 'unknown'), 'az': x.get('PreferredAvailabilityZone')}
               for x in group['NodeGroupMembers']]
    return {'at_utc': s1.stamp(), 'status': row['Status'], 'multi_az': row.get('MultiAZ'),
            'failover': row.get('AutomaticFailover'), 'pending': row.get('PendingModifiedValues', {}),
            'group_id': group['NodeGroupId'], 'endpoint': group.get('PrimaryEndpoint', {}).get('Address'), 'members': members,
            'primary': next((x['id'] for x in members if x['role'] == 'primary'), None)}


def ready(row):
    return (row['status'] == 'available' and row['multi_az'] == row['failover'] == 'enabled'
            and len(row['members']) == 2 and sorted(x['role'] for x in row['members']) == ['primary', 'replica']
            and len({x['az'] for x in row['members'] if x['az']}) == 2 and not any(row['pending'].values()))


def evaluate_pairs(probes, fault_elapsed):
    post = [x for x in probes if x['elapsed_seconds'] >= fault_elapsed]
    bad = [i for i, x in enumerate(post) if not (x['cache_ok'] and x['db_ok'])]
    good = post[(bad[-1] + 1 if bad else 0):]
    stable = len(good) >= 10
    return {'stable_after_fault': stable, 'interruption_observed': bool(bad),
            'recovery_seconds': (good[0]['completed_elapsed_seconds'] - fault_elapsed if bad and stable else None),
            'first_stable_at_utc': good[0]['completed_at_utc'] if stable else None,
            'note': 'No sampled interruption means continuity evidence, not a measured zero-second outage.'}


def prepare():
    connection = lab.current_stack()
    env = {k: v for k, v in os.environ.items() if k != 'TF_DATA_DIR'}
    lab.require(lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-raw', 'profile'], env=env).strip() == 'P4', 'p4_profile_required')
    paths = sorted((w1.LOCAL / 'load-tests').glob('P4-RDS-FAILOVER-*/verification-*.json'))
    lab.require(paths, 'rds_functional_audit_reference_required')
    reference_path = paths[-1]
    reference = lab.read_json(reference_path)
    excluded = {'load_generator_complete', 'load_process_exit_zero'}
    functional = {k: v for k, v in reference['checks'].items() if k not in excluded}
    lab.require(functional and all(functional.values()), 'rds_service_or_data_checks_not_passed')
    state_path = reference_path.with_name(reference_path.name.replace('verification-', 'event-state-after-'))
    _, dataset = w1.dataset()
    settings = lab.read_json(w1.LOCAL / 'load-data/settings.json')
    lab.require(settings['connection'] == connection and settings['prefix'] == dataset['dataset'], 'dataset_target_mismatch')
    initial = s1.counters(connection, dataset)
    lab.require(initial == lab.read_json(state_path), 'rds_post_test_counters_changed')
    db = rds.db_state(connection)
    lab.require(db['status'] == 'available' and db['multi_az'], 'healthy_rds_before_cache_fault_required')
    before = cache_state(connection)
    lab.require(ready(before), 'cache_multiaz_primary_replica_ready_required')
    groups = s1.aws(connection, 'autoscaling', 'describe-auto-scaling-groups',
                    '--auto-scaling-group-names', connection['asg_name'])['AutoScalingGroups']
    lab.require(len(groups) == 1 and len(groups[0]['TargetGroupARNs']) == 1, 'expected_asg_target_required')
    target = groups[0]['TargetGroupARNs'][0]
    apps = s1.snapshot(connection, target)
    lab.require(apps['min'] == apps['desired'] == 2 and apps['max'] == 4 and len(apps['instances']) == 2
                and all(x['lifecycle'] == 'InService' and x['health'] == 'Healthy' for x in apps['instances'])
                and {x['id'] for x in apps['instances']} == {x['id'] for x in apps['targets'] if x['state'] == 'healthy'}, 'two_healthy_apps_required')
    lab.require(w1.K6.is_file() and 'v2.4.0' in lab.execute([str(w1.K6), 'version']), 'pinned_k6_required')
    return {'connection': connection, 'dataset': dataset, 'before_counters': initial, 'before_cache': before,
            'before_apps': apps, 'before_db': db, 'target_group': target,
            'rds_reference': reference_path.parent.name, 'rds_reference_overall_passed': reference['all_checks_passed'],
            'rds_generator_failure_preserved': True, 'runner_sha256': s1.sha(Path(__file__)),
            'load_js_sha256': s1.sha(SCRIPT), 'shared_w1_js_sha256': s1.sha(w1.SCRIPT),
            'preallocated_vus_per_api': 40, 'max_vus_per_api': 80,
            'duration_seconds': DURATION, 'baseline_seconds': BASELINE, 'probe_pair_interval_seconds': 1,
            'probe_scope': 'Additional public list and uncached availability GETs; excluded from k6 counts. No business writes.'}


def send_fault(context, folder, elapsed):
    intent = {'requested_at_utc': s1.stamp(), 'elapsed_seconds': elapsed, 'operation': 'valkey_test_failover_once'}
    lab.write_new(folder / 'fault-intent.json', intent)
    try:
        s1.aws(context['connection'], 'elasticache', 'test-failover', '--replication-group-id', context['connection']['asg_name'],
                '--node-group-id', context['before_cache']['group_id'])
        acknowledged = True
    except Exception:
        acknowledged = False
    lab.write_new(folder / 'fault-command.json', {**intent, 'acknowledged': acknowledged, 'no_retry': True, 'response_at_utc': s1.stamp()})
    print('CACHE FAULT REQUESTED ONCE; observing promotion, API and resumed cache hits.', flush=True)


def cache_hits(context, after, states, ended):
    promoted = [x['cache'] for x in states if x['cache']['primary'] == after['primary']
                and x['cache']['primary'] != context['before_cache']['primary']]
    if not promoted:
        return {'points': 0, 'sum': 0, 'scope': 'New primary node CacheHits; not app hit/miss/error/bypass.'}
    first = dt.datetime.fromisoformat(promoted[0]['at_utc']).timestamp()
    start = dt.datetime.fromtimestamp((int(first)//60+1)*60, dt.timezone.utc)
    end = dt.datetime.fromisoformat(ended).replace(second=0, microsecond=0)
    if start >= end:
        return {'points': 0, 'sum': 0, 'scope': 'Metric window not yet available.'}
    result = s1.aws(context['connection'], 'cloudwatch', 'get-metric-statistics', '--namespace', 'AWS/ElastiCache',
                    '--metric-name', 'CacheHits', '--dimensions', 'Name=CacheClusterId,Value=' + after['primary'],
                    'Name=CacheNodeId,Value=0001', '--start-time', start.isoformat(), '--end-time', end.isoformat(),
                    '--period', '60', '--statistics', 'Sum')
    points = result['Datapoints']
    return {'points': len(points), 'sum': sum(x['Sum'] for x in points), 'start_at_utc': start.isoformat(),
            'end_at_utc': end.isoformat(), 'datapoints': points, 'scope': 'New primary node CacheHits; not application hit ratio.'}


def verify(folder, context=None):
    context = context or lab.read_json(folder / 'context.json')
    lab.require(lab.current_stack() == context['connection'], 'saved_cache_fault_target_mismatch')
    probes = [json.loads(x) for x in (folder / 'probes.jsonl').read_text().splitlines() if x.strip()]
    states = [json.loads(x) for x in (folder / 'states.jsonl').read_text().splitlines() if x.strip()]
    intent = lab.read_json(folder / 'fault-intent.json') if (folder / 'fault-intent.json').exists() else None
    observation = lab.read_json(folder / 'observation.json')
    load = lab.read_json(folder / 'load/result.json') if (folder / 'load/result.json').exists() else None
    baseline = [x for x in probes if x['elapsed_seconds'] < BASELINE]
    continuity = evaluate_pairs(probes, intent['elapsed_seconds']) if intent else None
    checks = {'fault_requested_once': intent is not None, 'baseline_ok': len(baseline) >= 20 and all(x['cache_ok'] and x['db_ok'] for x in baseline),
              'service_stable_after_fault': bool(continuity and continuity['stable_after_fault']),
              'load_generator_complete': bool(load and load['thresholds_passed']) and observation['load_codes'] == [0],
              'aws_observation_complete': not observation['errors'],
              'same_apps_observed': bool(states) and all({x['id'] for x in row['apps']['instances']}
                    == {x['id'] for x in context['before_apps']['instances']} for row in states)}
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    result = {'checked_at_utc': s1.stamp(), 'service_observation': continuity}
    try:
        after = cache_state(context['connection'])
        checks.update(cache_multiaz_available=ready(after), primary_promoted=after['primary'] != context['before_cache']['primary'],
                      primary_endpoint_unchanged=after['endpoint'] == context['before_cache']['endpoint'])
        result['after_cache'] = after
        events = s1.aws(context['connection'], 'elasticache', 'describe-events', '--source-type', 'replication-group',
                        '--source-identifier', context['connection']['asg_name'], '--start-time', intent['requested_at_utc'])['Events'] if intent else []
        lab.write_new(folder / ('cache-events-' + stamp + '.json'), events)
        checks['completed_event_observed'] = any('failover' in x['Message'].lower() and 'completed' in x['Message'].lower() for x in events)
        hits = cache_hits(context, after, states, observation['ended_at_utc'])
        result['new_primary_cache_hits'] = hits
        checks['new_primary_cache_use_observed'] = hits['points'] > 0 and hits['sum'] > 0
        final = s1.counters(context['connection'], context['dataset'])
        checks['event_counters_unchanged'] = final == context['before_counters']
        lab.write_new(folder / ('event-state-after-' + stamp + '.json'), final)
        db = rds.db_state(context['connection'])
        checks['rds_available_after'] = db['status'] == 'available' and db['multi_az']
        result['after_db'] = db
    except Exception:
        checks['postcheck_complete'] = False
    result.update(checks=checks, all_checks_passed=all(checks.values()))
    lab.write_new(folder / ('verification-' + stamp + '.json'), result)
    dots = ''.join(f'<circle cx="{50+row["elapsed_seconds"]*1.5:.1f}" cy="{y}" r="2" fill="{"#16a34a" if row[key] else "#dc2626"}"/>'
                   for row in probes for key, y in [('cache_ok', 70), ('db_ok', 140)])
    x = 50 + (intent['elapsed_seconds'] if intent else BASELINE)*1.5
    page = ('<!doctype html><meta charset="utf-8"><title>Valkey failover</title><body style="font:18px sans-serif;margin:30px">'
            '<h1>P4 Valkey 전환·서비스 연속성</h1><p>녹색 성공 / 빨강 실패. 위: 목록 조회, 아래: 캐시 제외 DB 조회. 1초 목표 간격의 표본.</p>'
            f'<svg viewBox="0 0 1020 210">{dots}<path d="M{x:.1f} 20V170" stroke="#111"/>'
            '<text x="50" y="195">0s</text><text x="900" y="195">600s</text></svg>'
            f'<p>Service observation: {continuity}</p><p>All checks passed: {result["all_checks_passed"]}</p>'
            '<p>관측된 중단이 없으면 0초 복구로 표시하지 않음. 승격·완료 이벤트·새 primary CacheHits는 verification에서 별도 확인.</p></body>')
    (folder / ('recovery-' + stamp + '.html')).write_text(page, encoding='utf-8')
    print('VERIFIED: checks_passed=' + str(result['all_checks_passed']).lower() + '; ' + folder.name, flush=True)
    return 0 if result['all_checks_passed'] else 1


def run():
    lab.require(not list((w1.LOCAL / 'load-tests').glob('P4-CACHE-FAILOVER-*/fault-intent.json')), 'cache_fault_already_requested_use_verify_no_repeat')
    context = prepare()
    folder = w1.LOCAL / 'load-tests' / ('P4-CACHE-FAILOVER-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    folder.mkdir(parents=True)
    lab.write_new(folder / 'context.json', context)
    probes, errors, codes = [], [], []
    stop, cancel = threading.Event(), threading.Event()
    def load():
        try:
            codes.append(w1.phase(folder, 'load', DURATION, argparse.Namespace(rps=20), context['connection'], context['dataset'], script=SCRIPT, stop_event=cancel))
        except Exception:
            errors.append({'collector': 'k6_phase'})
    worker = threading.Thread(target=load, daemon=True); worker.start()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        log = folder / 'load/console.log'
        if log.exists() and 'CACHE_LOAD_READY_UTC=' in log.read_text(encoding='utf-8', errors='replace'):
            break
        if not worker.is_alive():
            raise lab.DataError('load_failed_before_cache_fault')
        time.sleep(.2)
    else:
        cancel.set(); worker.join(timeout=20)
        raise lab.DataError('load_readiness_missing_no_fault_sent')
    started = time.monotonic()
    lab.write_new(folder / 'measurement.json', {'started_at_utc': s1.stamp(), 'seconds': DURATION, 'probe_target_interval_seconds': 1})
    def fault():
        if not stop.wait(BASELINE):
            rows = [x for x in probes if x['elapsed_seconds'] < BASELINE]
            if len(rows) >= 20 and all(x['cache_ok'] and x['db_ok'] for x in rows) and worker.is_alive():
                try:
                    send_fault(context, folder, time.monotonic()-started)
                except Exception:
                    errors.append({'collector': 'fault_intent_record'})
            else:
                print('NO FAULT: baseline not healthy.', flush=True)
    def observe():
        with (folder / 'states.jsonl').open('w', encoding='utf-8') as output:
            while not stop.is_set():
                try:
                    output.write(json.dumps({'cache': cache_state(context['connection']),
                        'apps': s1.snapshot(context['connection'], context['target_group'])}) + '\n'); output.flush()
                except Exception:
                    errors.append({'at_utc': s1.stamp(), 'collector': 'cache_asg_alb'})
                stop.wait(30)
    fault_worker = threading.Thread(target=fault, daemon=True)
    observer = threading.Thread(target=observe, daemon=True)
    fault_worker.start(); observer.start()
    client = lab.Client(context['connection']['base_url'])
    event = context['dataset']['events'][0]['id']
    try:
        next_due = started
        with (folder / 'probes.jsonl').open('w', encoding='utf-8') as output:
            while time.monotonic()-started < DURATION:
                stop.wait(max(0, next_due-time.monotonic()))
                if time.monotonic()-started >= DURATION:
                    break
                elapsed, at = time.monotonic()-started, s1.stamp()
                cs, cb, cm = rds.request(client, 'GET', '/api/events?page=0&size=12')
                ds, db, dm = rds.request(client, 'GET', f'/api/events/{event}/availability')
                data = (cb or {}).get('data')
                cache_ok = bool(cs == 200 and cb and cb.get('success') and isinstance(data, dict)
                                and data.get('totalElements') == 20 and len(data.get('items', [])) == 12)
                row = {'at_utc': at, 'elapsed_seconds': elapsed, 'completed_at_utc': s1.stamp(),
                       'completed_elapsed_seconds': time.monotonic()-started, 'cache_ok': cache_ok,
                       'db_ok': rds.read_valid(ds, db, event), 'cache_status': cs, 'db_status': ds, 'cache_ms': cm, 'db_ms': dm}
                probes.append(row); output.write(json.dumps(row)+'\n'); output.flush()
                if len(probes) % 30 == 0:
                    print(f'Pairs={len(probes)}; cache_failed={sum(not x["cache_ok"] for x in probes)}; db_failed={sum(not x["db_ok"] for x in probes)}.', flush=True)
                next_due = max(next_due+1, time.monotonic())
    except BaseException:
        cancel.set()
        raise
    finally:
        stop.set(); fault_worker.join(timeout=20); observer.join(timeout=50); worker.join(timeout=30)
        if worker.is_alive():
            cancel.set(); worker.join(timeout=20)
        lab.write_new(folder / 'observation.json', {'ended_at_utc': s1.stamp(), 'errors': errors, 'load_codes': codes,
                      'probe_pairs': len(probes), 'aws_poll_seconds': 30, 'target_probe_interval_seconds': 1})
    return verify(folder, context)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    start = commands.add_parser('run')
    start.add_argument('--confirm-cache-failover', action='store_true', required=True)
    commands.add_parser('verify')
    args = parser.parse_args()
    try:
        if args.command == 'run':
            return run()
        paths = sorted((w1.LOCAL / 'load-tests').glob('P4-CACHE-FAILOVER-*'))
        lab.require(paths, 'cache_run_missing')
        return verify(paths[-1])
    except KeyboardInterrupt:
        print('STOP: partial results preserved; no automatic fault retry.', file=sys.stderr)
    except Exception as exc:
        print('STOP: ' + (str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__) + '; private diagnostics suppressed.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
