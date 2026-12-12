"""Operator-run S1: stop one backend, retain reads, observe ALB/ASG recovery."""

import argparse
import csv
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('s1_w1_support', ROOT / 'scripts/load/run_w1.py')
w1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(w1)
lab = w1.lab
SCRIPT = ROOT / 'tests/load/s1-read.js'
DURATION, BASELINE, RPS = 600, 60, 20
COMPOSE = ('docker compose --project-name event-platform-aws '
           '--env-file /run/event-platform/compose.env -f config/compose/aws.yml')


def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def aws(connection, *arguments):
    # In particular, an uncertain SendCommand response must never trigger a retry.
    result = subprocess.run(['aws', '--region', connection['region'], '--no-cli-pager',
                             '--cli-connect-timeout', '3', '--cli-read-timeout', '10',
                             *arguments, '--output', 'json'], cwd=ROOT, capture_output=True,
                            env={**os.environ, 'AWS_PAGER': '', 'AWS_CLI_AUTO_PROMPT': 'off',
                                 'AWS_CLI_OUTPUT_ENCODING': 'UTF-8',
                                 'AWS_MAX_ATTEMPTS': '1'}, timeout=15)
    lab.require(result.returncode == 0, 'aws_call_failed_private_diagnostics_suppressed')
    return json.loads(result.stdout.decode('utf-8-sig'))


def snapshot(connection, target_group):
    groups = aws(connection, 'autoscaling', 'describe-auto-scaling-groups',
                 '--auto-scaling-group-names', connection['asg_name'])['AutoScalingGroups']
    lab.require(len(groups) == 1, 'expected_asg_missing')
    group = groups[0]
    targets = aws(connection, 'elbv2', 'describe-target-health',
                  '--target-group-arn', target_group)['TargetHealthDescriptions']
    return {'at_utc': stamp(), 'desired': group['DesiredCapacity'], 'min': group['MinSize'],
            'max': group['MaxSize'], 'health_check_type': group['HealthCheckType'],
            'grace_seconds': group['HealthCheckGracePeriod'],
            'instances': [{'id': item['InstanceId'], 'lifecycle': item['LifecycleState'],
                           'health': item['HealthStatus'], 'az': item['AvailabilityZone'],
                           'launch_version': item.get('LaunchTemplate', {}).get('Version')}
                          for item in group['Instances']],
            'targets': [{'id': item['Target']['Id'], 'state': item['TargetHealth']['State'],
                         'reason': item['TargetHealth'].get('Reason')}
                        for item in targets]}


def healthy(state, count):
    nodes = {item['id'] for item in state['instances']}
    good = {item['id'] for item in state['targets'] if item['state'] == 'healthy'}
    return (state['min'] == state['max'] == state['desired'] == count
            and state['health_check_type'] == 'ELB' and len(nodes) == count and nodes == good
            and all(item['lifecycle'] == 'InService' and item['health'] == 'Healthy'
                    for item in state['instances']))


def counters(connection, dataset):
    client = lab.Client(connection['base_url'])
    result = {}
    for event in dataset['events']:
        status, body = client.request('GET', '/api/events/' + event['id'] + '/availability')
        item = body.get('data', {})
        lab.require(status == 200 and body.get('success') and item.get('eventId') == event['id']
                    and item.get('capacity') == event['capacity']
                    and isinstance(item.get('registeredCount'), int)
                    and 0 <= item['registeredCount'] <= item['capacity']
                    and item.get('remaining') == item['capacity'] - item['registeredCount'],
                    'public_event_counter_invalid')
        result[event['id']] = {key: item[key] for key in ('capacity', 'registeredCount', 'remaining')}
    return result


def probe(base):
    started, clock = stamp(), time.monotonic()
    row = {'at_utc': started, 'ok': False, 'status': 0, 'instance': None, 'version': None}
    try:
        request = urllib.request.Request(base + '/api/events?page=0&size=1',
                                         headers={'Connection': 'close', 'User-Agent': 'lab-s1-probe'})
        with urllib.request.build_opener(lab.NoRedirect()).open(request, timeout=1) as response:
            row['status'] = response.status
            body = json.loads(response.read(65536))
            for key, header in (('instance', 'X-App-Instance'), ('version', 'X-App-Version')):
                value = response.headers.get(header, '')
                if re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', value):
                    row[key] = value
            row['ok'] = (response.status == 200 and body.get('success') is True
                         and body.get('data', {}).get('totalElements') == 20
                         and len(body['data'].get('items', [])) == 1
                         and row['instance'] is not None and row['version'] is not None)
    except urllib.error.HTTPError as error:
        row['status'] = error.code
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, TypeError, AttributeError, KeyError):
        pass
    row['duration_ms'] = round((time.monotonic() - clock) * 1000, 3)
    return row


def latest():
    paths = list((w1.LOCAL / 'load-tests').glob('P[01]-S1-*'))
    lab.require(paths, 's1_preparation_missing')
    return max(paths, key=lambda path: path.name.split('-S1-')[1])


def prepare(profile):
    connection = lab.current_stack()
    env = dict(os.environ)
    env.pop('TF_DATA_DIR', None)
    outputs = json.loads(lab.execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-json'], env=env))
    lab.require(outputs['profile']['value'] == profile, 'unexpected_terraform_profile')
    _, dataset = w1.dataset()
    settings = lab.read_json(w1.LOCAL / 'load-data/settings.json')
    lab.require(settings['connection'] == connection and settings['prefix'] == dataset['dataset'], 'dataset_target_mismatch')
    balancers = aws(connection, 'elbv2', 'describe-load-balancers')['LoadBalancers']
    balancers = [item for item in balancers if 'http://' + item['DNSName'] == connection['base_url']]
    lab.require(len(balancers) == 1, 'expected_alb_missing')
    groups = aws(connection, 'elbv2', 'describe-target-groups',
                 '--load-balancer-arn', balancers[0]['LoadBalancerArn'])['TargetGroups']
    lab.require(len(groups) == 1 and groups[0]['HealthCheckPath'] == '/healthz/alb', 'backend_health_check_required')
    target_group = groups[0]['TargetGroupArn']
    state = snapshot(connection, target_group)
    count = {'P0': 1, 'P1': 2}[profile]
    lab.require(healthy(state, count), 'fixed_healthy_profile_required')
    target = sorted(item['id'] for item in state['instances'])[0]
    info = aws(connection, 'ssm', 'describe-instance-information',
               '--filters', json.dumps([{'Key': 'InstanceIds', 'Values': [target]}]))['InstanceInformationList']
    lab.require(len(info) == 1 and info[0]['PingStatus'] == 'Online', 'fault_target_ssm_not_online')
    sample = probe(connection['base_url'])
    lab.require(sample['ok'], 'database_backed_api_probe_failed')
    lab.require(w1.K6.is_file() and 'v2.4.0' in lab.execute([str(w1.K6), 'version']), 'pinned_k6_2_4_0_required')
    run = w1.LOCAL / 'load-tests' / f"{profile}-S1-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}"
    run.mkdir(parents=True)
    lab.write_new(run / 'context.json', {'connection': connection, 'profile': profile, 'target': target,
                  'target_group': target_group, 'count': count, 'prepared_at_utc': stamp(),
                  'dataset': dataset, 'before_counters': counters(connection, dataset), 'before_state': state,
                  'version': sample['version'], 'runner_sha256': sha(Path(__file__)),
                  'load_script_sha256': sha(SCRIPT), 'shared_runner_sha256': sha(Path(w1.__file__)),
                  'app_bundle_sha256': lab.read_json(w1.LOCAL / 'lab-release.json')['bundle_sha256']})
    lab.write_new(run / 'plan-summary.json', {'profile': profile, 'app_nodes': count,
                  'fault': 'stop backend container on exactly one prepared node via SSM',
                  'expected': 'ALB detection, ASG EC2 replacement, same application and database',
                  'target_alias': 'app-A', 'rps': RPS, 'duration_seconds': DURATION,
                  'baseline_seconds': BASELINE, 'probe_interval_seconds': 1,
                  'probe_timeout_seconds': 1, 'aws_poll_interval_seconds': 10,
                  'health_check': {key: groups[0][key] for key in
                    ('HealthCheckPath', 'HealthCheckIntervalSeconds', 'HealthyThresholdCount', 'UnhealthyThresholdCount')},
                  'health_grace_seconds': state['grace_seconds'], 'prepared_at_utc': stamp(),
                  'requires_operator_flag': '--confirm-stop-backend'})
    print(f'READY: {profile}, {count} healthy app node(s), target app-A; backend stop then ASG replacement expected.')
    print(f'Results: .local/load-tests/{run.name}/ ; inspect plan-summary.json before run.')


def remote_script(action):
    lab.require(action in ('stop', 'start'), 'invalid_backend_action')
    verb = 'stop --timeout 5' if action == 'stop' else 'start'
    verify = [f'test -z "$({COMPOSE} ps --status running --quiet backend)"',
              "printf 'S1_FRONTEND_HTTP=%s\\n' \"$(curl --silent --max-time 2 --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8080/healthz)\""] if action == 'stop' else []
    return '\n'.join(['set -eu', 'cd /opt/event-platform/current',
                      'test -f /run/event-platform/compose.env',
                      "printf 'S1_REQUESTED=%s\\n' \"$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)\"",
                      f'{COMPOSE} {verb} backend >/dev/null 2>&1',
                      *verify,
                      "printf 'S1_FINISHED=%s\\n' \"$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)\""])


def send(context, action):
    response = aws(context['connection'], 'ssm', 'send-command', '--instance-ids', context['target'],
                   '--document-name', 'AWS-RunShellScript', '--timeout-seconds', '30',
                   '--comment', 'Operator authorized S1 backend ' + action,
                   '--parameters', json.dumps({'commands': [remote_script(action)], 'executionTimeout': ['30']}))
    return response['Command']['CommandId']


def command_state(context, command_id):
    response = aws(context['connection'], 'ssm', 'get-command-invocation',
                   '--command-id', command_id, '--instance-id', context['target'])
    # Only fixed markers may be retained, never raw command stdout/stderr.
    markers = dict(re.findall(r'^S1_(REQUESTED|FINISHED)=([0-9T:.Z-]+)$',
                              response.get('StandardOutputContent', ''), re.MULTILINE))
    return {'at_utc': stamp(), 'status': response['Status'], 'response_code': response.get('ResponseCode'),
            'markers': markers, 'frontend_alive': bool(re.search(r'^S1_FRONTEND_HTTP=200$',
                                      response.get('StandardOutputContent', ''), re.MULTILINE))}


def derive(probes, states, fault, target, count):
    moment = lambda value: dt.datetime.fromisoformat(value)
    after = [row for row in probes if moment(row['at_utc']) >= moment(fault)]
    failures = [row for row in after if not row['ok']]
    start = failures[0]['at_utc'] if failures else fault
    streak, first, service, stable = 0, None, None, None
    for row in after:
        if moment(row['at_utc']) < moment(start):
            continue
        if not row['ok']:
            streak, first = 0, None
        else:
            first = first or row['at_utc']
            streak += 1
            if streak == 10:
                service, stable = first, row['at_utc']
                break
    detect = removed = capacity = None
    for state in states:
        if moment(state['at_utc']) < moment(fault):
            continue
        target_states = {item['id']: item['state'] for item in state['targets']}
        if target_states.get(target) == 'unhealthy' and detect is None:
            detect = state['at_utc']
        if target_states.get(target) != 'healthy' and removed is None:
            removed = state['at_utc']
        nodes = {item['id'] for item in state['instances']}
        served = {row['instance'] for row in after if row['ok'] and moment(row['at_utc']) <= moment(state['at_utc'])}
        if target not in nodes and healthy(state, count) and nodes <= served:
            capacity = state['at_utc']
            break
    return {'t0_utc': fault, 't_detect_observed_utc': detect, 't_target_not_healthy_observed_utc': removed,
            't_first_failure_utc': failures[0]['at_utc'] if failures else None,
            't_service_utc': service, 't_stable_utc': stable, 't_capacity_observed_utc': capacity,
            'probe_failures': len(failures), 'probe_samples': len(after),
            'no_outage_observed': not failures}


def run_fault():
    run = latest()
    lab.require(not (run / 'started.json').exists(), 's1_already_started_use_status_no_repeat_fault')
    context = lab.read_json(run / 'context.json')
    connection = context['connection']
    lab.require(lab.current_stack() == connection, 'prepared_target_changed')
    lab.require(0 <= (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(context['prepared_at_utc'])).total_seconds() <= 1800,
                'preparation_older_than_30_minutes_prepare_again')
    lab.require(context['runner_sha256'] == sha(Path(__file__)) and context['load_script_sha256'] == sha(SCRIPT)
                and context['shared_runner_sha256'] == sha(Path(w1.__file__)), 'prepared_source_changed')
    state = snapshot(connection, context['target_group'])
    lab.require(healthy(state, context['count']) and state['instances'] == context['before_state']['instances'],
                'prepared_healthy_nodes_changed')
    lab.require(counters(connection, context['dataset']) == context['before_counters'], 'prepared_event_state_changed')
    folder = run / 'measurement'
    folder.mkdir()
    lab.write_new(folder / 'input.json', {'base_url': connection['base_url'], 'rps': RPS,
                  'duration_seconds': DURATION, 'baseline_seconds': BASELINE,
                  'event_ids': [item['id'] for item in context['dataset']['events']]})
    lab.write_new(run / 'started.json', {'started_at_utc': stamp()})
    stop = threading.Event()
    probes, states, command_records = [], [], []
    collector_errors = []
    command_id = [None]

    def watch_http():
        with (run / 'probes.jsonl').open('w', encoding='utf-8') as output:
            while not stop.is_set():
                clock = time.monotonic()
                row = probe(connection['base_url'])
                probes.append(row)
                output.write(json.dumps(row) + '\n')
                output.flush()
                stop.wait(max(0, 1 - (time.monotonic() - clock)))

    def watch_aws():
        with (run / 'aws-states.jsonl').open('w', encoding='utf-8') as output, \
                (run / 'command-states.jsonl').open('w', encoding='utf-8') as commands:
            while not stop.is_set():
                try:
                    row = snapshot(connection, context['target_group'])
                    states.append(row)
                    output.write(json.dumps(row) + '\n')
                    output.flush()
                    if command_id[0]:
                        record = command_state(context, command_id[0])
                        command_records.append(record)
                        commands.write(json.dumps(record) + '\n')
                        commands.flush()
                except Exception:
                    collector_errors.append({'at_utc': stamp(), 'collector': 'aws'})
                stop.wait(10)

    env = {key: value for key, value in os.environ.items() if not key.startswith('K6_')}
    env.update(LOAD_INPUT=(folder / 'input.json').as_posix(), LOAD_OUTPUT=folder.as_posix(),
               K6_WEB_DASHBOARD='true', K6_WEB_DASHBOARD_PORT='-1', K6_WEB_DASHBOARD_OPEN='false',
               K6_WEB_DASHBOARD_PERIOD='1s', K6_WEB_DASHBOARD_EXPORT=(folder / 'dashboard.html').as_posix(),
               K6_NO_USAGE_REPORT='true', K6_NO_COLOR='true')
    workers = [threading.Thread(target=watch_http, daemon=True), threading.Thread(target=watch_aws, daemon=True)]
    fault, interrupted, process, load_ready = None, False, None, None
    started = stamp()
    try:
        with (folder / 'console.log').open('wb') as output, (folder / 'generator.csv').open('w', newline='') as resources:
            writer = csv.writer(resources)
            writer.writerow(['at_utc', 'cpu_seconds', 'rss_bytes'])
            process = subprocess.Popen([str(w1.K6), 'run', '--quiet', '--no-color', str(SCRIPT)],
                                       cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT)
            for worker in workers:
                worker.start()
            clock, last_print, ready_clock = time.monotonic(), -30, None
            print(f'S1: {RPS} RPS, {DURATION}s total; backend fault after {BASELINE}s healthy baseline.', flush=True)
            while process.poll() is None:
                elapsed = time.monotonic() - clock
                lab.require(elapsed <= DURATION + 30, 'k6_exceeded_bounded_window_preserve_partial_run')
                if ready_clock is None:
                    match = re.search(r'S1_LOAD_READY_UTC=([0-9T:.Z-]+)', (folder / 'console.log').read_text(encoding='utf-8', errors='replace')[:16384])
                    if match:
                        ready_clock, load_ready = time.monotonic(), match.group(1)
                    lab.require(ready_clock is not None or elapsed < 20, 'k6_setup_marker_missing_no_fault_sent')
                if ready_clock is not None and time.monotonic() - ready_clock >= BASELINE and fault is None:
                    lab.require(len(probes) >= max(2, int(BASELINE * 5 / 6)) and all(row['ok'] for row in probes),
                                'baseline_not_healthy_no_fault_sent')
                    state = snapshot(connection, context['target_group'])
                    lab.require(healthy(state, context['count']) and state['instances'] == context['before_state']['instances'],
                                'fault_target_changed_no_fault_sent')
                    fault = stamp()
                    lab.write_new(run / 'fault-attempt.json', {'sent_at_utc': fault, 'target': context['target']})
                    # One call only. The attempt marker survives unknown network outcomes.
                    command_id[0] = send(context, 'stop')
                    lab.write_new(run / 'fault-command.json', {'command_id': command_id[0], 'sent_at_utc': fault})
                    print('FAULT SENT: backend on app-A; observing ALB/ASG and API recovery.', flush=True)
                sample = w1.process_sample(process)
                writer.writerow([stamp(), sample[0] if sample else None, sample[1] if sample else None])
                resources.flush()
                if elapsed - last_print >= 30:
                    print(f'Observing: {int(elapsed)}s; probes={len(probes)}, failed={sum(not row["ok"] for row in probes)}.', flush=True)
                    last_print = elapsed
                time.sleep(1)
    except BaseException:
        interrupted = True
        raise
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=15)
        stop.set()
        for worker in workers:
            if worker.ident:
                worker.join(timeout=55)
        lab.write_new(run / 'execution.json', {'started_at_utc': started, 'ended_at_utc': stamp(),
                      'interrupted': interrupted, 'k6_exit_code': process.returncode if process else None,
                      'load_ready_at_utc': load_ready,
                      'fault_attempted': fault is not None, 'collector_errors': collector_errors})
        lab.write_new(run / 'command-states.json', command_records)
    after = counters(connection, context['dataset'])
    lab.write_new(run / 'after-counters.json', after)
    markers = [row['markers']['REQUESTED'] for row in command_records if 'REQUESTED' in row['markers']]
    effective_fault = markers[0] if markers else fault
    lab.require(effective_fault is not None, 'fault_not_sent_preserve_partial_run')
    timeline = derive(probes, states, effective_fault, context['target'], context['count'])
    for name, key in (('service_recovery_seconds', 't_service_utc'), ('capacity_recovery_seconds', 't_capacity_observed_utc')):
        timeline[name] = ((dt.datetime.fromisoformat(timeline[key]) - dt.datetime.fromisoformat(effective_fault)).total_seconds()
                          if timeline[key] else None)
    result = lab.read_json(folder / 'result.json') if (folder / 'result.json').is_file() else {}
    checks = {'remote_stop_confirmed': any(row['status'] == 'Success' and 'FINISHED' in row['markers'] for row in command_records),
              'frontend_remained_up': any(row.get('frontend_alive') for row in command_records),
              'load_completed': process.returncode == 0 and result.get('generator_thresholds_passed') is True,
              'baseline_load_healthy': result.get('baseline_failure_rate') == 0,
              'service_recovered': timeline['t_stable_utc'] is not None,
              'replacement_serving': timeline['t_capacity_observed_utc'] is not None,
              'final_state_healthy': bool(states) and healthy(states[-1], context['count'])
                                     and len(probes) >= 10 and all(row['ok'] for row in probes[-10:]),
              'event_counters_preserved': after == context['before_counters'],
              'same_app_version': all(row['version'] == context['version'] for row in probes if row['ok'])}
    lab.write_new(run / 'verification.json', {'checked_at_utc': stamp(), 'timeline': timeline,
                  'checks': checks, 'all_checks_passed': all(checks.values()),
                  'limitations': 'HTTP event counters only, not a full SQL row audit; AWS state polling ~10s. '
                                 'Intentional outage errors are retained, not judged by normal W1 availability thresholds.'})
    try:
        activities = aws(connection, 'autoscaling', 'describe-scaling-activities',
                         '--auto-scaling-group-name', connection['asg_name'], '--max-records', '20')['Activities']
        lab.write_new(run / 'scaling-activities.json', activities)
    except Exception:
        print('NOTE: scaling activity export unavailable; keep AWS state samples and check the console.', flush=True)
    print(f'FINISHED: probe failures={timeline["probe_failures"]}; checks_passed={str(all(checks.values())).lower()}.')
    print(f'Results: .local/load-tests/{run.name}/ ; preserve dashboard, probes and AWS states before destroy.')
    return 0 if all(checks.values()) else 1


def status_or_recover(recover=False):
    context = lab.read_json(latest() / 'context.json')
    lab.require(lab.current_stack() == context['connection'], 'prepared_target_changed')
    state = snapshot(context['connection'], context['target_group'])
    print(f'STATUS: healthy={str(healthy(state, context["count"])).lower()}, app_nodes={len(state["instances"])}.')
    if recover:
        lab.require(any(item['id'] == context['target'] and item['lifecycle'] == 'InService'
                        for item in state['instances']), 'original_node_no_longer_in_service_do_not_restart_another_node')
        send(context, 'start')
        print('RECOVERY SENT: start backend on original app-A only; use status and verify web access.')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('prepare').add_argument('--profile', choices=['P0', 'P1'], default='P0')
    commands.add_parser('run').add_argument('--confirm-stop-backend', action='store_true', required=True)
    commands.add_parser('status')
    commands.add_parser('recover').add_argument('--confirm-start-backend', action='store_true', required=True)
    args = parser.parse_args()
    try:
        if args.command == 'prepare':
            prepare(args.profile)
            return 0
        return run_fault() if args.command == 'run' else status_or_recover(args.command == 'recover')
    except KeyboardInterrupt:
        print('STOP: observation interrupted; a sent fault is not undone. Use status; preserve partial results.', file=sys.stderr)
    except Exception as exc:
        label = str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__
        print('STOP: ' + label + '; private diagnostics suppressed. Use status; do not repeat a fault.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
