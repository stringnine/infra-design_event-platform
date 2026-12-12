"""Operator-run fixed-two-node P2 growth baseline; GET load and read-only AWS observation."""

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('growth_s1', ROOT / 'scripts/load/run_s1.py')
s1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s1)
w1, lab = s1.w1, s1.lab
SCRIPT = ROOT / 'tests/load/growth-read.js'
STAGES = [{'name': name, 'seconds': seconds, 'target_rps': target} for name, seconds, target in
          [('normal', 120, 20), ('ramp_up', 120, 200), ('peak', 600, 200), ('ramp_down', 120, 20), ('recovery', 120, 20)]]


def expected_requests(stages):
    previous, total = 20, 0
    for stage in stages:
        total += (previous + stage['target_rps']) * stage['seconds'] / 2
        previous = stage['target_rps']
    return int(total)


def run():
    initial = {}
    connection, source, dataset, group = w1.preflight('P2', initial_state=initial)
    lab.require(w1.K6.is_file() and 'v2.4.0' in lab.execute([str(w1.K6), 'version']), 'pinned_k6_2_4_0_required')
    latest = sorted((w1.LOCAL / 'load-tests').glob('P2-W1-200rps-*'))
    lab.require(latest and (latest[-1] / 'measurement/result.json').exists(), 'p2_full_measurement_required')
    reference = lab.read_json(latest[-1] / 'measurement/result.json')
    lab.require(reference['unexpected_error_rate'] == 0 and reference['dropped_iterations'] == 0
                and lab.read_json(latest[-1] / 'postcheck.json')['all_checks_passed'], 'p2_data_or_request_safety_review_required')
    run_dir = w1.LOCAL / 'load-tests' / ('P2-GROWTH-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    run_dir.mkdir(parents=True)
    target_group = group['TargetGroupARNs'][0]
    meta = {'profile': 'P2', 'workload': 'S2-W1-growth', 'stages': STAGES,
            'duration_seconds': sum(item['seconds'] for item in STAGES), 'expected_requests': expected_requests(STAGES),
            'request_coverage_threshold': .999, 'drop_threshold': 0, 'api_error_rate_threshold': .01,
            'api_p95_threshold_ms': 300, 'request_mix': {'list': .25, 'detail': .25, 'availability': .5},
            'data_registered_count': sum(item['registeredCount'] for item in initial.values()),
            'initial_state_sha256': hashlib.sha256(json.dumps(initial, sort_keys=True).encode()).hexdigest(),
            'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'growth_js_sha256': hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
            'shared_w1_js_sha256': hashlib.sha256(w1.SCRIPT.read_bytes()).hexdigest(),
            'app_bundle_sha256': lab.read_json(w1.LOCAL / 'lab-release.json')['bundle_sha256'],
            'reference': latest[-1].name, 'reference_thresholds_passed': reference['thresholds_passed'],
            'aws_poll_seconds': 30, 'constant_rate_original_verdict_unchanged': True,
            'note': 'Prospective ramp coverage criterion; no retroactive pass of the preceding exact-count test. Read-only observations, no scaling policy or desired-capacity writes.'}
    lab.write_new(run_dir / 'metadata.json', meta)
    lab.write_new(run_dir / 'event-state-before.json', initial)
    print('P2 fixed 2 nodes: normal 2m -> ramp up 2m -> peak 10m -> ramp down 2m -> recovery 2m.', flush=True)
    stop, states, failures = threading.Event(), [], []

    def observe():
        with (run_dir / 'asg-states.jsonl').open('w', encoding='utf-8') as output:
            while not stop.is_set():
                try:
                    row = s1.snapshot(connection, target_group)
                    states.append(row)
                    output.write(json.dumps(row) + '\n')
                    output.flush()
                except Exception:
                    failures.append({'at_utc': s1.stamp(), 'collector': 'asg_alb'})
                stop.wait(30)

    worker = threading.Thread(target=observe, daemon=True)
    worker.start()
    try:
        code = w1.phase(run_dir, 'growth', meta['duration_seconds'], argparse.Namespace(rps=200), connection, dataset,
                        script=SCRIPT, config_extra={'start_rps': 20, 'stages': STAGES,
                            'expected_requests': meta['expected_requests'],
                            'run_description': 'fixed P2 two nodes; 20 -> 200 -> 20 RPS, 18 minutes'})
    finally:
        stop.set()
        worker.join(timeout=40)
        lab.write_new(run_dir / 'observation.json', {'ended_at_utc': s1.stamp(), 'samples': len(states),
                      'errors': failures, 'poll_seconds': 30})
    final = {}
    after_connection, _, _, after_group = w1.preflight('P2', initial_state=final)
    checks = {'same_target': after_connection == connection, 'event_state_unchanged': initial == final,
              'same_two_nodes': {item['InstanceId'] for item in group['Instances']}
                                == {item['InstanceId'] for item in after_group['Instances']},
              'fixed_two_healthy_observed': bool(states) and all(s1.healthy(row, 2) for row in states),
              'aws_observation_complete': not failures, 'k6_thresholds_passed': code == 0}
    lab.write_new(run_dir / 'event-state-after.json', final)
    lab.write_new(run_dir / 'verification.json', {'checked_at_utc': s1.stamp(), 'checks': checks,
                  'all_checks_passed': all(checks.values())})
    try:
        activities = s1.aws(connection, 'autoscaling', 'describe-scaling-activities',
                             '--auto-scaling-group-name', connection['asg_name'], '--max-records', '20')['Activities']
        lab.write_new(run_dir / 'scaling-activities.json', activities)
    except Exception:
        print('NOTE: activity export unavailable; preserve ASG state samples.', flush=True)
    print(f"FINISHED: checks_passed={str(all(checks.values())).lower()}; .local/load-tests/{run_dir.name}/")
    return 0 if all(checks.values()) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=['P2'], default='P2')
    parser.add_argument('--confirm-load', action='store_true', required=True)
    parser.parse_args()
    try:
        return run()
    except KeyboardInterrupt:
        print('STOP: interrupted; partial results preserved.', file=sys.stderr)
    except Exception as exc:
        print('STOP: ' + (str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__) + '; private diagnostics suppressed.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
