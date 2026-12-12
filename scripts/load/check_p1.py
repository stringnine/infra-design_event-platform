"""Read-only P1 readiness check after an operator applies the reviewed plan."""

import argparse
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('p1_s1_support', ROOT / 'scripts/load/run_s1.py')
s1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s1)
lab = s1.lab


def evaluate(before, after, probes, baseline, counters):
    nodes = {item['id'] for item in after['instances']}
    initial_nodes = {item['id'] for item in before['instances']}
    served = {row['instance'] for row in probes if row['ok']}
    expected_launch = {item.get('launch_version') for item in baseline['before_state']['instances']}
    return {
        'asg_and_alb_healthy': s1.healthy(before, 2) and s1.healthy(after, 2),
        'nodes_stable_during_check': nodes == initial_nodes,
        'two_availability_zones': len({item['az'] for item in after['instances']}) == 2,
        'same_launch_template_version': {item.get('launch_version') for item in after['instances']} == expected_launch,
        'all_40_api_probes_ok': len(probes) == 40 and all(row['ok'] for row in probes),
        'both_registered_nodes_served_api': len(nodes) == 2 and served == nodes,
        'same_application_version': bool(probes) and all(row['ok'] and row['version'] == baseline['version'] for row in probes),
        'event_counters_preserved': counters is not None and counters == baseline['before_counters'],
    }


def check():
    connection = lab.current_stack()
    env = dict(os.environ)
    env.pop('TF_DATA_DIR', None)
    profile = lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-raw', 'profile'], env=env).strip()
    lab.require(profile == 'P1', 'p1_apply_required_before_check')
    baseline = lab.read_json(s1.latest() / 'context.json')
    lab.require(connection == baseline['connection'], 'unexpected_stack_or_database')
    before = s1.snapshot(connection, baseline['target_group'])
    probes, counters = [], None
    if s1.healthy(before, 2):
        print('Checking 40 anonymous API reads across both app nodes; no login or application writes.', flush=True)
        for _ in range(40):
            probes.append(s1.probe(connection['base_url']))
            time.sleep(.25)
        counters = s1.counters(connection, baseline['dataset'])
    after = s1.snapshot(connection, baseline['target_group'])
    checks = evaluate(before, after, probes, baseline, counters)
    folder = s1.w1.LOCAL / 'profile-checks'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ('P1-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json')
    report = {'checked_at_utc': s1.stamp(), 'profile': profile, 'before': before, 'after': after,
              'api_probes': probes, 'after_event_counters': counters,
              'checks': checks, 'all_checks_passed': all(checks.values()),
              'limitation': 'Bounded HTTP readiness sample and public event counters; not a load benchmark or full SQL audit.'}
    lab.write_new(path, report)
    healthy_targets = sum(item['state'] == 'healthy' for item in after['targets'])
    print(f"ASG min/desired/max={after['min']}/{after['desired']}/{after['max']}; nodes={len(after['instances'])}; "
          f"ALB healthy={healthy_targets}; AZs={len({item['az'] for item in after['instances']})}.")
    for n, node in enumerate(sorted(after['instances'], key=lambda item: item['id'])):
        count = sum(row['ok'] and row['instance'] == node['id'] for row in probes)
        print(f"  app-{chr(65+n)}: successful API samples={count}")
    for key, value in checks.items():
        print(f"  {key}={str(value).lower()}")
    print(f"{'PASS' if all(checks.values()) else 'WAIT/REVIEW'}: results saved to .local/profile-checks/{path.name}")
    return 0 if all(checks.values()) else 1


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        return check()
    except Exception as exc:
        label = str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__
        print('STOP: ' + label + '; private diagnostics suppressed. This check made no infrastructure or data changes.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
