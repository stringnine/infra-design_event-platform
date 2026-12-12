"""Operator-run P3 growth and bounded scale-in observation; no node access or capacity writes."""

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('p3_growth_support', ROOT / 'scripts/load/run_growth.py')
core = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(core)
s1, w1, lab = core.s1, core.w1, core.lab
TAIL = ROOT / 'tests/load/scale-in-read.js'
MAX_TAIL_CHUNKS = 10


def healthy_count(row):
    nodes = {item['id'] for item in row['instances']
             if item['lifecycle'] == 'InService' and item['health'] == 'Healthy'}
    return len(nodes & {item['id'] for item in row['targets'] if item['state'] == 'healthy'})


def restored(row):
    return (row['min'] == 2 and row['max'] == 4 and row['desired'] == 2
            and len(row['instances']) == 2 and healthy_count(row) == 2
            and row['health_check_type'] == 'ELB')


def recovered(rows, core_end):
    return (len(rows) >= 2 and all(row['at_utc'] >= core_end and restored(row) for row in rows[-2:]))


def evaluate(rows, core_end):
    during = [row for row in rows if row['at_utc'] <= core_end]
    return {'capacity_bounds_kept': bool(rows) and all(row['min'] == 2 and row['max'] == 4
                and 2 <= row['desired'] <= 4 and row['health_check_type'] == 'ELB' for row in rows),
            'at_least_two_healthy_observed': bool(rows) and all(healthy_count(row) >= 2 for row in rows),
            'scale_out_desired_observed': any(row['desired'] > 2 for row in during),
            'additional_healthy_capacity_observed': any(healthy_count(row) > 2 for row in during),
            'returned_to_two_after_core': recovered(rows, core_end)}


def policy_valid(policy, target):
    tracking = policy.get('TargetTrackingConfiguration', {})
    metric = tracking.get('PredefinedMetricSpecification', {})
    return (policy.get('PolicyType') == 'TargetTrackingScaling' and tracking.get('TargetValue') == 3000
            and tracking.get('DisableScaleIn') is False
            and metric.get('PredefinedMetricType') == 'ALBRequestCountPerTarget'
            and metric.get('ResourceLabel', '').endswith('/' + target.split(':')[-1]))


def prepare():
    connection = lab.current_stack()
    env = {key: value for key, value in os.environ.items() if key != 'TF_DATA_DIR'}
    output = json.loads(lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-json'], env=env))
    lab.require(output['profile']['value'] == 'P3' and output['provision_only']['value'] is False, 'p3_app_mode_required')
    paths = sorted((w1.LOCAL / 'load-tests').glob('P2-GROWTH-*'))
    lab.require(paths, 'p2_growth_baseline_missing')
    baseline = paths[-1]
    reference = lab.read_json(baseline / 'metadata.json')
    lab.require(lab.read_json(baseline / 'verification.json')['all_checks_passed']
                and lab.read_json(baseline / 'growth/result.json')['thresholds_passed']
                and lab.read_json(baseline / 'growth/execution.json')['k6_exit_code'] == 0, 'p2_growth_baseline_not_passed')
    lab.require(reference['stages'] == core.STAGES
                and reference['growth_js_sha256'] == s1.sha(core.SCRIPT)
                and reference['shared_w1_js_sha256'] == s1.sha(w1.SCRIPT)
                and reference['app_bundle_sha256'] == lab.read_json(w1.LOCAL / 'lab-release.json')['bundle_sha256'],
                'p2_comparison_inputs_changed')
    group = s1.aws(connection, 'autoscaling', 'describe-auto-scaling-groups',
                   '--auto-scaling-group-names', connection['asg_name'])['AutoScalingGroups']
    lab.require(len(group) == 1 and len(group[0]['TargetGroupARNs']) == 1, 'p3_asg_target_missing')
    group = group[0]
    target = group['TargetGroupARNs'][0]
    state = s1.snapshot(connection, target)
    lab.require(restored(state) and len({item['az'] for item in state['instances']}) == 2, 'p3_initial_two_healthy_required')
    reference_states = [json.loads(line) for line in (baseline / 'asg-states.jsonl').read_text().splitlines() if line.strip()]
    lab.require(reference_states and {item['id'] for item in reference_states[-1]['instances']}
                == {item['id'] for item in state['instances']}
                and {item['launch_version'] for item in reference_states[-1]['instances']}
                == {item['launch_version'] for item in state['instances']}, 'p2_initial_nodes_or_template_changed')
    policies = s1.aws(connection, 'autoscaling', 'describe-policies',
                      '--auto-scaling-group-name', connection['asg_name'])['ScalingPolicies']
    lab.require(len(policies) == 1, 'single_reviewed_p3_policy_required')
    policy = policies[0]
    lab.require(policy_valid(policy, target), 'p3_policy_mismatch')
    _, dataset = w1.dataset()
    settings = lab.read_json(w1.LOCAL / 'load-data/settings.json')
    lab.require(settings['connection'] == connection and settings['prefix'] == dataset['dataset'], 'p3_dataset_target_mismatch')
    initial = s1.counters(connection, dataset)
    lab.require(initial == lab.read_json(baseline / 'event-state-after.json'), 'p2_event_state_changed')
    lab.require(w1.K6.is_file() and 'v2.4.0' in lab.execute([str(w1.K6), 'version']), 'pinned_k6_2_4_0_required')
    return connection, dataset, target, state, initial, baseline, reference, policy


def export_capacity(run_dir, rows):
    if not rows:
        return
    parse = lambda value: dt.datetime.fromisoformat(value).timestamp()
    first, last = parse(rows[0]['at_utc']), parse(rows[-1]['at_utc'])
    span = max(last - first, 1)
    lines = []
    for label, color, get in [('Desired', '#ea580c', lambda row: row['desired']),
                               ('InService', '#2563eb', lambda row: sum(x['lifecycle'] == 'InService' for x in row['instances'])),
                               ('ALB + ASG healthy', '#16a34a', healthy_count)]:
        points = ' '.join(f"{60+(parse(row['at_utc'])-first)/span*900:.1f},{230-get(row)*45}" for row in rows)
        lines.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{points}"/>')
        lines.append(f'<p style="color:{color}">{label}</p>')
    grid = ''.join(f'<text x="30" y="{235-n*45}">{n}</text><path d="M60 {230-n*45}H960" stroke="#ddd"/>' for n in range(5))
    chart = ''.join(item for item in lines if item.startswith('<polyline'))
    legend = ''.join(item for item in lines if item.startswith('<p'))
    page = ('<!doctype html><meta charset="utf-8"><title>P3 scaling observation</title>'
            '<body style="font:18px sans-serif;max-width:1100px;margin:30px auto">'
            '<h1>P3 자동 확장·축소 관측</h1><p>30초 간격 표본. 겹치는 선은 같은 대수이며 표본 사이 변화는 미확인.</p>'
            f'<svg viewBox="0 0 1020 275">{grid}{chart}<text x="60" y="265">0 min</text>'
            f'<text x="850" y="265">{span/60:.1f} min</text></svg>{legend}'
            f'<p>UTC {rows[0]["at_utc"]} ~ {rows[-1]["at_utc"]}</p>'
            '<p>성능 비교: growth/dashboard.html의 공통 18분만 사용. 이후 구간은 축소 관측용 20 RPS.</p></body>')
    (run_dir / 'scaling.html').write_text(page, encoding='utf-8')


def run():
    connection, dataset, target, before, initial, baseline, reference, policy = prepare()
    run_dir = w1.LOCAL / 'load-tests' / ('P3-GROWTH-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    run_dir.mkdir(parents=True)
    meta = {'profile': 'P3', 'workload': 'S2-W1-growth', 'reference': baseline.name,
            'stages': core.STAGES, 'duration_seconds': 1080, 'expected_requests': core.expected_requests(core.STAGES),
            'request_mix': reference['request_mix'], 'request_coverage_threshold': .999,
            'app_bundle_sha256': reference['app_bundle_sha256'], 'growth_js_sha256': s1.sha(core.SCRIPT),
            'shared_w1_js_sha256': s1.sha(w1.SCRIPT), 'runner_sha256': s1.sha(Path(__file__)),
            'tail_js_sha256': s1.sha(TAIL), 'initial_state_sha256': hashlib.sha256(json.dumps(initial, sort_keys=True).encode()).hexdigest(),
            'policy_target_per_target_per_minute': 3000, 'tail_rps': 20, 'tail_chunk_seconds': 120,
            'tail_max_seconds': 1200, 'aws_poll_seconds': 30,
            'first_request_scope': 'Additional public GET probe per observation; first observed response, not exact first request. Excluded from k6 counts.',
            'cache_readiness_scope': 'Verified P2 reference, same starting nodes/template/bundle; no new SSM or node diagnostics.',
            'no_manual_capacity_writes': True}
    lab.write_new(run_dir / 'metadata.json', meta)
    lab.write_new(run_dir / 'event-state-before.json', initial)
    lab.write_new(run_dir / 'before-state.json', before)
    lab.write_new(run_dir / 'policy.json', policy)
    rows, failures, probes = [before], [], []
    stop = threading.Event()

    def observe():
        previous = None
        with (run_dir / 'asg-states.jsonl').open('w', encoding='utf-8') as states, \
                (run_dir / 'api-probes.jsonl').open('w', encoding='utf-8') as requests:
            while not stop.is_set():
                try:
                    row = s1.snapshot(connection, target)
                    rows.append(row)
                    states.write(json.dumps(row) + '\n'); states.flush()
                    counts = (row['desired'], healthy_count(row))
                    if counts != previous:
                        print(f'Capacity observed: desired={counts[0]}, healthy={counts[1]}.', flush=True)
                        previous = counts
                    probe = s1.probe(connection['base_url'])
                    probes.append(probe)
                    requests.write(json.dumps(probe) + '\n'); requests.flush()
                except Exception:
                    failures.append({'at_utc': s1.stamp(), 'collector': 'asg_alb'})
                stop.wait(30)

    worker = threading.Thread(target=observe, daemon=True)
    worker.start()
    codes, core_end = [], None
    try:
        codes.append(w1.phase(run_dir, 'growth', 1080, argparse.Namespace(rps=200), connection, dataset,
                     script=core.SCRIPT, config_extra={'start_rps': 20, 'stages': core.STAGES,
                     'expected_requests': meta['expected_requests'], 'run_description': 'P3 auto scaling; same 18-minute P2 curve'}))
        core_end = lab.read_json(run_dir / 'growth/execution.json')['ended_at_utc']
        if codes[0] == 0:
            for number in range(1, MAX_TAIL_CHUNKS + 1):
                if recovered(rows, core_end):
                    break
                print(f'Scale-in observation {number}/{MAX_TAIL_CHUNKS}: 20 RPS for 2 minutes; capacity is never set manually.', flush=True)
                codes.append(w1.phase(run_dir, f'scale-in-{number:02}', 120, argparse.Namespace(rps=20),
                                      connection, dataset, script=TAIL))
                if codes[-1] != 0:
                    break
    finally:
        stop.set(); worker.join(timeout=40)
        lab.write_new(run_dir / 'observation.json', {'ended_at_utc': s1.stamp(), 'samples': len(rows),
                      'errors': failures, 'extra_api_probe_count': len(probes),
                      'extra_api_probe_failures': sum(not row['ok'] for row in probes), 'poll_seconds': 30})
        export_capacity(run_dir, rows)
    try:
        final = s1.counters(connection, dataset)
    except Exception:
        final = None
    lab.write_new(run_dir / 'event-state-after.json', final)
    checks = evaluate(rows, core_end)
    original_nodes = {row['id'] for row in before['instances']}
    checks.update(event_state_unchanged=final == initial, aws_observation_complete=not failures,
                  load_thresholds_passed=all(code == 0 for code in codes),
                  same_observed_app_version=len({row['version'] for row in probes if row['ok']}) == 1,
                  new_node_served_observed=any(row['ok'] and row['instance'] and row['instance'] not in original_nodes for row in probes))
    first_seen = {}
    for row in probes:
        if row['ok'] and row['instance']:
            first_seen.setdefault(row['instance'], row['at_utc'])
    lab.write_new(run_dir / 'verification.json', {'checked_at_utc': s1.stamp(), 'checks': checks,
                  'all_checks_passed': all(checks.values()), 'core_ended_at_utc': core_end,
                  'maximum_desired_observed': max(row['desired'] for row in rows),
                  'maximum_healthy_observed': max(healthy_count(row) for row in rows),
                  'first_observed_api_response_by_node': first_seen, 'tail_chunks': len(codes) - 1,
                  'timing_scope': '30-second observations plus API/AWS latency; not exact transition or first-request instants.'})
    try:
        activities = s1.aws(connection, 'autoscaling', 'describe-scaling-activities',
                             '--auto-scaling-group-name', connection['asg_name'], '--max-records', '50')['Activities']
        lab.write_new(run_dir / 'scaling-activities.json', activities)
    except Exception:
        print('NOTE: scaling activity export unavailable; preserve state samples.', flush=True)
    print(f'FINISHED: checks_passed={str(all(checks.values())).lower()}; .local/load-tests/{run_dir.name}/', flush=True)
    return 0 if all(checks.values()) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-load', action='store_true', required=True)
    parser.parse_args()
    try:
        return run()
    except KeyboardInterrupt:
        print('STOP: interrupted; partial results preserved. No manual scaling performed.', file=sys.stderr)
    except Exception as exc:
        print('STOP: ' + (str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__) + '; private diagnostics suppressed.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
