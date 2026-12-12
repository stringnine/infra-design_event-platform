"""Operator-run W1 baseline. Read-only HTTP traffic; no resource or application writes."""

import argparse
import csv
import ctypes
from ctypes import wintypes
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / '.local'
SCRIPT = ROOT / 'tests/load/w1-read.js'
K6 = LOCAL / 'tools/k6/k6.exe'
SPEC = importlib.util.spec_from_file_location('lab_data_support', ROOT / 'scripts/data/prepare_lab_data.py')
lab = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lab)


def dataset():
    paths = list((LOCAL / 'load-data').glob('result-*.json'))
    lab.require(paths, 'dataset_result_missing')
    path = max(paths, key=lambda item: item.stat().st_mtime)
    result = lab.read_json(path)
    events = result['events']
    lab.require(result['users'] == 3000 and result['admins'] == 1 and len(events) == 20
                and len({event['id'] for event in events}) == 20
                and result['tls_verify_full'] and result['sample_user_login'], 'dataset_result_invalid')
    return path, result


def stack_preflight(profile='P0'):
    lab.require(profile in ('P0', 'P1', 'P2'), 'supported_w1_profile_required')
    connection = lab.current_stack()
    env = dict(os.environ)
    env.pop('TF_DATA_DIR', None)
    outputs = json.loads(lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-json'], env=env))
    lab.require(outputs['profile']['value'] == profile and outputs['provision_only']['value'] is False,
                profile.lower() + '_app_mode_required')
    asg = lab.aws(connection['region'], 'autoscaling', 'describe-auto-scaling-groups',
                  '--auto-scaling-group-names', connection['asg_name'])['AutoScalingGroups']
    lab.require(len(asg) == 1, 'asg_missing')
    group = asg[0]
    count = 1 if profile == 'P0' else 2
    lab.require((group['MinSize'], group['MaxSize'], group['DesiredCapacity']) == (count, count, count)
                and group['HealthCheckType'] == 'ELB' and len(group['Instances']) == count
                and all(item['LifecycleState'] == 'InService' and item['HealthStatus'] == 'Healthy'
                        for item in group['Instances']), 'p0_healthy_fixed_single_node_required' if profile == 'P0'
                else profile.lower() + '_healthy_fixed_two_nodes_required')
    if profile in ('P1', 'P2'):
        lab.require(len(group.get('TargetGroupARNs', [])) == 1, profile.lower() + '_single_target_group_required')
        targets = lab.aws(connection['region'], 'elbv2', 'describe-target-health',
                          '--target-group-arn', group['TargetGroupARNs'][0])['TargetHealthDescriptions']
        lab.require({item['Target']['Id'] for item in targets if item['TargetHealth']['State'] == 'healthy'}
                    == {item['InstanceId'] for item in group['Instances']}, profile.lower() + '_all_targets_healthy_required')
    if profile == 'P2':
        paths = list(LOCAL.glob('p2-cache-check-*.json'))
        lab.require(paths, 'run_cache_probe_before_p2_load')
        proof = lab.read_json(max(paths))
        age = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(proof['checked_at_utc'])).total_seconds()
        lab.require(proof['all_checks_passed'] and proof['connection'] == connection
                    and set(proof['nodes']) == {item['InstanceId'] for item in group['Instances']}
                    and 0 <= age <= 1800, 'p2_cache_proof_stale_or_nodes_changed_run_cache_probe_again')
    return connection, group


def preflight(profile='P0', *, initial_state=None):
    connection, group = stack_preflight(profile)
    path, result = dataset()
    settings = lab.read_json(LOCAL / 'load-data/settings.json')
    lab.require(settings['connection'] == connection and settings['prefix'] == result['dataset'], 'dataset_target_mismatch')
    client = lab.Client(connection['base_url'])
    status, listing = client.request('GET', '/api/events?page=0&size=12')
    lab.require(status == 200 and listing.get('success') and listing['data']['totalElements'] == 20, 'w1_requires_frozen_twenty_events')
    expected = None
    if profile in ('P1', 'P2'):
        references = list((LOCAL / 'load-tests').glob('P1-S1-*/context.json'))
        lab.require(references, 'p1_s1_dataset_reference_required')
        baseline = lab.read_json(max(references))
        lab.require(baseline['connection'] == connection and baseline['dataset']['dataset'] == result['dataset']
                    and set(baseline['before_counters']) == {event['id'] for event in result['events']}
                    and baseline['app_bundle_sha256'] == lab.read_json(LOCAL / 'lab-release.json')['bundle_sha256'],
                    'p1_comparison_reference_mismatch')
        expected = baseline['before_counters']
    for event in result['events']:
        status, body = client.request('GET', '/api/events/' + event['id'] + '/availability')
        item = body['data']
        lab.require(status == 200 and body.get('success') and item['eventId'] == event['id']
                    and item['capacity'] == event['capacity'] and isinstance(item['registeredCount'], int)
                    and 0 <= item['registeredCount'] <= item['capacity']
                    and item['remaining'] == item['capacity'] - item['registeredCount'], 'w1_initial_event_state_changed')
        state = {key: item[key] for key in ('capacity', 'registeredCount', 'remaining')}
        lab.require((item['status'] == 'OPEN' and item['registeredCount'] == 0) if expected is None
                    else state == expected[event['id']], 'w1_initial_event_state_changed')
        if initial_state is not None:
            initial_state[event['id']] = state
    return connection, path, result, group


def process_sample(process):
    """Windows CPU seconds and RSS; a null sample is explicitly retained on failure."""
    if os.name != 'nt':
        return None
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    times = [wintypes.FILETIME() for _ in range(4)]
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    if not kernel.GetProcessTimes(wintypes.HANDLE(int(process._handle)), *[ctypes.byref(value) for value in times]):
        return None
    seconds = sum((value.dwHighDateTime << 32) + value.dwLowDateTime for value in times[2:]) / 10_000_000
    class Memory(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage',
                                                'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
                                                'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage')]
    memory = Memory()
    memory.cb = ctypes.sizeof(memory)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Memory), wintypes.DWORD]
    rss = memory.WorkingSetSize if psapi.GetProcessMemoryInfo(wintypes.HANDLE(int(process._handle)), ctypes.byref(memory), memory.cb) else None
    return seconds, rss


def phase(run_dir, phase_name, seconds, args, connection, result, *, script=None,
          config_extra=None, extra_env=None, sample_interval=5, stop_event=None):
    folder = run_dir / phase_name
    folder.mkdir()
    config = {'base_url': connection['base_url'], 'event_ids': [event['id'] for event in result['events']],
              'rps': args.rps, 'duration_seconds': seconds, 'phase': phase_name}
    if config_extra:
        lab.require(not set(config_extra).intersection(config), 'conflicting_load_configuration')
        config.update(config_extra)
    lab.write_new(folder / 'input.json', config)
    env = {key: value for key, value in os.environ.items() if not key.startswith('K6_')}
    env.update(W1_INPUT=(folder / 'input.json').as_posix(), W1_OUTPUT=folder.as_posix(),
               LOAD_INPUT=(folder / 'input.json').as_posix(), LOAD_OUTPUT=folder.as_posix(),
               K6_WEB_DASHBOARD='true', K6_WEB_DASHBOARD_PORT='-1', K6_WEB_DASHBOARD_OPEN='false',
               K6_WEB_DASHBOARD_PERIOD='1s',
               K6_WEB_DASHBOARD_EXPORT=(folder / 'dashboard.html').as_posix(), K6_NO_USAGE_REPORT='true',
               K6_NO_COLOR='true', K6_SUMMARY_TREND_STATS='min,med,avg,p(95),p(99),max')
    if extra_env:
        lab.require(set(extra_env) <= {'W2_SESSIONS'}, 'unexpected_load_environment')
        env.update(extra_env)
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    description = config.get('run_description', f'{args.rps} RPS for {seconds}s')
    print(f'Starting {phase_name}: {description}. Results: .local/load-tests/{run_dir.name}/{phase_name}/', flush=True)
    with (folder / 'console.log').open('wb') as log, (folder / 'generator.csv').open('w', encoding='utf-8', newline='') as resources:
        writer = csv.writer(resources)
        writer.writerow(['utc', 'cpu_one_core_percent', 'cpu_all_cores_percent', 'rss_bytes'])
        process = subprocess.Popen([str(K6), 'run', '--quiet', '--no-color', str(script or SCRIPT)], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        last_time, last_cpu = time.monotonic(), None
        try:
            while process.poll() is None:
                if stop_event is not None and stop_event.is_set():
                    process.terminate()
                    process.wait(timeout=15)
                    break
                sample = process_sample(process)
                now = time.monotonic()
                if sample:
                    cpu, rss = sample
                    percent = (cpu - last_cpu) / (now - last_time) * 100 if last_cpu is not None else None
                    writer.writerow([dt.datetime.now(dt.timezone.utc).isoformat(), percent,
                                     percent / (os.cpu_count() or 1) if percent is not None else None, rss])
                    last_time, last_cpu = now, cpu
                else:
                    writer.writerow([dt.datetime.now(dt.timezone.utc).isoformat(), None, None, None])
                resources.flush()
                if stop_event is None:
                    time.sleep(sample_interval)
                else:
                    stop_event.wait(sample_interval)
        except BaseException:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=15)
            raise
    ended = dt.datetime.now(dt.timezone.utc).isoformat()
    lab.write_new(folder / 'execution.json', {'started_at_utc': started, 'ended_at_utc': ended, 'k6_exit_code': process.returncode})
    report_path = folder / 'result.json'
    if not report_path.is_file():
        raise lab.DataError('k6_result_missing_inspect_private_console_log')
    report = lab.read_json(report_path)
    print(f"{phase_name}: requests={report['requests']}, actual_rps={report['actual_rps']:.2f}, "
          f"unexpected_error_rate={report['unexpected_error_rate']}, dropped_iterations={report['dropped_iterations']}", flush=True)
    for api, values in report['apis'].items():
        print(f"  {api}: requests={values['requests']}, p50={values.get('med')}ms, p95={values.get('p(95)')}ms, p99={values.get('p(99)')}ms", flush=True)
    print(f"  thresholds_passed={report['thresholds_passed']}; k6_exit_code={process.returncode}", flush=True)
    return process.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=['P0', 'P1', 'P2'], default='P0')
    parser.add_argument('--rps', type=int, choices=[20, 50, 100, 200], default=20)
    parser.add_argument('--warmup-seconds', type=int, default=120)
    parser.add_argument('--seconds', type=int, default=600)
    parser.add_argument('--confirm-load', action='store_true', required=True)
    args = parser.parse_args()
    try:
        lab.require(args.warmup_seconds >= 120 and args.warmup_seconds <= 600
                    and 60 <= args.seconds <= 1200 and args.seconds % 4 == 0, 'invalid_bounded_durations')
        lab.require(K6.is_file(), 'run_scripts_load_Install_K6_ps1_first')
        version = lab.execute([str(K6), 'version']).strip()
        lab.require('v2.4.0' in version, 'pinned_k6_2_4_0_required')
        initial_state = {}
        connection, path, result, group = preflight(args.profile, initial_state=initial_state)
        timestamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        run_dir = LOCAL / 'load-tests' / f'{args.profile}-W1-{args.rps}rps-{timestamp}'
        run_dir.mkdir(parents=True)
        release = lab.read_json(LOCAL / 'lab-release.json')
        meta = {'profile': args.profile, 'workload': 'W1', 'target_rps': args.rps, 'warmup_seconds': args.warmup_seconds,
                'measurement_seconds': args.seconds, 'dataset': result['dataset'], 'event_count': 20,
                'dataset_result_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'load_script_sha256': hashlib.sha256(SCRIPT.read_bytes()).hexdigest(), 'app_bundle_sha256': release['bundle_sha256'],
                'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'initial_event_state_sha256': hashlib.sha256(json.dumps(initial_state, sort_keys=True).encode()).hexdigest(),
                'initial_registered_count': sum(item['registeredCount'] for item in initial_state.values()),
                'git_revision': lab.execute(['git', 'rev-parse', 'HEAD']).strip(),
                'git_worktree_dirty': bool(lab.execute(['git', 'status', '--porcelain']).strip()),
                'k6_version': version, 'generator_os': platform.platform(), 'generator_logical_cpus': os.cpu_count(),
                'app_node_count': len(group['Instances']),
                'availability_zones': sorted({item['AvailabilityZone'] for item in group['Instances'] if 'AvailabilityZone' in item}),
                'launch_template_version': group['Instances'][0].get('LaunchTemplate', {}).get('Version'),
                'request_mix': {'list': 0.25, 'detail': 0.25, 'availability': 0.5},
                'limitation': 'Local Internet path included; each phase uses fresh k6 VUs and connections. No login or POST.'}
        if args.profile in ('P1', 'P2'):
            meta['comparison_note'] = 'Existing registrations are preserved and validated against P1 S1. '
            meta['comparison_note'] += 'Initial P0 W1 used zero registrations; do not attribute a cross-state difference solely to app node count.'
        if args.profile == 'P2':
            meta['cache_metric_scope'] = 'Valkey server keyspace counters; not application lookup hit/miss/error/bypass.'
            meta['cache_initial_state'] = 'Not flushed. Readiness primes the list cache; this is a warm comparison, not a controlled empty-cache benchmark.'
        lab.write_new(run_dir / 'event-state-before.json', initial_state)
        lab.write_new(run_dir / 'metadata.json', meta)
        cache = None
        if args.profile == 'P2':
            spec = importlib.util.spec_from_file_location('w1_cache_probe', ROOT / 'scripts/load/cache_probe.py')
            cache = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cache)
            lab.write_new(run_dir / 'cache-before-warmup.json', cache.collect(connection, [group['Instances'][0]['InstanceId']]))
        warmup = phase(run_dir, 'warmup', args.warmup_seconds, args, connection, result)
        if cache:
            lab.write_new(run_dir / 'cache-after-warmup.json', cache.collect(connection, [group['Instances'][0]['InstanceId']]))
        if warmup:
            print('STOP: warmup did not pass; measurement not started. Preserve all results.', flush=True)
            return 1
        code = phase(run_dir, 'measurement', args.seconds, args, connection, result)
        if cache:
            lab.write_new(run_dir / 'cache-after-measurement.json', cache.collect(connection, [group['Instances'][0]['InstanceId']]))
        if args.profile in ('P1', 'P2'):
            final_state = {}
            final_connection, _, _, final_group = preflight(args.profile, initial_state=final_state)
            checks = {'same_target': final_connection == connection, 'event_state_unchanged': final_state == initial_state,
                      'same_app_nodes': {item['InstanceId'] for item in group['Instances']}
                                        == {item['InstanceId'] for item in final_group['Instances']}}
            lab.write_new(run_dir / 'event-state-after.json', final_state)
            lab.write_new(run_dir / 'postcheck.json', {'checked_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                          'checks': checks, 'all_checks_passed': all(checks.values())})
            lab.require(all(checks.values()), 'p1_post_measurement_state_changed_preserve_results')
        print('FINISHED: preserve both phases and CloudWatch graphs for the recorded UTC interval.', flush=True)
        return 0 if code == 0 else 1
    except KeyboardInterrupt:
        print('STOP: interrupted; partial local results preserved.', file=sys.stderr)
        return 1
    except Exception as exc:
        label = str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__
        print('STOP: ' + label + '; private diagnostics suppressed.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
