"""Operator correctness checks: capacity competition and same-user duplicate requests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / '.local'
SPEC = importlib.util.spec_from_file_location('booking_support', Path(__file__).with_name('run_w2.py'))
w2 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(w2)
w1, lab = w2.w1, w2.lab
SCRIPT = ROOT / 'tests/load/registration-consistency.js'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def latest():
    folders = sorted((LOCAL / 'load-tests').glob('P0-CONSISTENCY-*'), key=lambda p: p.name)
    lab.require(folders, 'prepare_consistency_first')
    return folders[-1]


def check_sessions(items, needed):
    lab.require(len(items) >= needed and len({item['user_id'] for item in items[:needed]}) == needed,
                'distinct_prepared_users_required')
    lab.require(all(item['expires_at'] > time.time() + 120 for item in items[:needed]), 'prepared_sessions_expired')


def empty(state, capacity):
    lab.require(state['capacity'] == capacity and state['rows'] == state['registered_count'] == 0
                and state['duplicate_pairs'] == state['unexpected_users'] == 0, 'case_requires_untouched_empty_event')


def context():
    connection, group = w1.stack_preflight()
    source, dataset = w1.dataset()
    prior = w2.latest()
    lab.require(lab.read_json(prior / 'connection.json') == connection, 'prior_w2_target_mismatch')
    verifications = sorted(prior.glob('verification-*.json'), key=lambda p: p.name)
    lab.require(verifications and lab.read_json(verifications[-1])['all_checks_passed'], 'review_completed_w2_first')
    settings = lab.read_json(LOCAL / 'load-data/settings.json')
    lab.require(settings['connection'] == connection and settings['prefix'] == dataset['dataset'], 'dataset_target_mismatch')
    return connection, source, dataset, prior, group


def prepare(case):
    connection, source, dataset, prior, group = context()
    selected = ['capacity', 'duplicate'] if case == 'all' else [case]
    definitions = {
        'capacity': {'slot': 20, 'capacity': 50, 'request_count': 500, 'expected_confirmed': 50, 'expected_code': 'EVENT_FULL'},
        'duplicate': {'slot': 18, 'capacity': 1000, 'request_count': 20, 'expected_confirmed': 1, 'expected_code': 'ALREADY_REGISTERED'},
    }
    cases = {}
    for name in selected:
        spec = definitions[name]
        target = dataset['events'][spec['slot'] - 1]['id']
        state = w2.snapshot(connection, target, dataset['dataset'])
        empty(state, spec['capacity'])
        cases[name] = {**spec, 'target_event_id': target, 'db_before': state}
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    run = LOCAL / 'load-tests' / f'P0-CONSISTENCY-{stamp}'
    (run / 'preparation').mkdir(parents=True)
    needed = 500 if 'capacity' in selected else 1
    prior_ready = lab.read_json(prior / 'preparation/result.json')
    prior_sessions = prior / 'preparation/sessions.json'
    lab.require(prior_ready['sessions_sha256'] == sha(prior_sessions), 'prior_sessions_file_changed')
    sessions = lab.read_json(prior_sessions)[:needed]
    reused = all(item['expires_at'] > time.time() + 180 for item in sessions) and len(sessions) == needed
    counts = {'GET': 0, 'POST': 0}
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    if not reused:
        sessions = []
        credentials = lab.read_json(LOCAL / 'load-data/users.json')[:needed]
        lab.require(len(credentials) == needed and all(item['loginId'] == dataset['dataset'] + '_u' + str(i + 1).zfill(5)
                    for i, item in enumerate(credentials)), 'synthetic_user_range_mismatch')
        lock = threading.Lock()
        class CountedClient(lab.Client):
            def request(self, method, path, data=None):
                with lock:
                    counts[method] += 1
                return super().request(method, path, data)
        def login(item):
            client = CountedClient(connection['base_url'])
            user = client.login(item['loginId'], item['password'])
            lab.require(user['loginId'] == item['loginId'] and user['role'] == 'USER', 'user_identity_mismatch')
            return w2.session_from_client(client, user)
        with ThreadPoolExecutor(max_workers=2) as pool:
            for start in range(0, needed, 2):
                sessions.extend(pool.map(login, credentials[start:start + 2]))
                if len(sessions) % 50 == 0:
                    print(f'Prepared {len(sessions)}/{needed} sessions; no registration requests sent.', flush=True)
    check_sessions(sessions, needed)
    lab.write_new(run / 'preparation/sessions.json', sessions)
    lab.write_new(run / 'preparation/result.json', {'started_at_utc': started,
                  'ended_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'ready': True,
                  'sessions': len(sessions), 'reused_w2_sessions': reused, 'http_requests': counts,
                  'sessions_sha256': sha(run / 'preparation/sessions.json'), 'registration_posts': 0})
    lab.write_new(run / 'connection.json', connection)
    lab.write_new(run / 'dataset.json', dataset)
    lab.write_new(run / 'metadata.json', {'profile': 'P0', 'workload': 'consistency', 'cases': cases,
                  'dataset': dataset['dataset'], 'prior_w2_run': prior.name,
                  'dataset_sha256': sha(source), 'load_script_sha256': sha(SCRIPT),
                  'runner_sha256': sha(Path(__file__)), 'shared_runner_sha256': sha(Path(w1.__file__)),
                  'app_bundle_sha256': lab.read_json(LOCAL / 'lab-release.json')['bundle_sha256'],
                  'k6_version': lab.execute([str(w1.K6), 'version']).strip(),
                  'launch_template_version': group['Instances'][0].get('LaunchTemplate', {}).get('Version'),
                  'git_revision': lab.execute(['git', 'rev-parse', 'HEAD']).strip(),
                  'git_worktree_dirty': bool(lab.execute(['git', 'status', '--porcelain']).strip())})
    print(f'PASS: cases={",".join(selected)}, sessions={needed}, reused_w2_sessions={str(reused).lower()}; no bookings sent.', flush=True)


def mine_count(connection, target, session):
    request = urllib.request.Request(connection['base_url'] + '/api/registrations/me?eventId=' + target,
                                     headers={'Accept': 'application/json', 'Cookie': session['cookie']})
    opener = urllib.request.build_opener(lab.NoRedirect())
    try:
        with opener.open(request, timeout=20) as response:
            body = json.load(response)
            lab.require(response.status == 200 and body.get('success'), 'own_registration_check_failed')
            return body['data']['totalElements']
    except Exception:
        return None


def audit_checks(state, spec):
    expected = spec['expected_confirmed']
    return {'expected_rows': state['rows'] == expected, 'expected_unique_users': state['distinct_users'] == expected,
            'counter_matches': state['registered_count'] == state['rows'] == expected,
            'no_duplicate_pairs': state['duplicate_pairs'] == 0, 'no_unexpected_users': state['unexpected_users'] == 0,
            'capacity_unchanged': state['capacity'] == spec['capacity'], 'no_overbooking': state['rows'] <= state['capacity'],
            'tls': state['tls'] is True}


def verify_case(run, name):
    connection = lab.read_json(run / 'connection.json')
    lab.require(connection == lab.current_stack(), 'run_target_mismatch')
    meta = lab.read_json(run / 'metadata.json')
    spec = meta['cases'][name]
    state = w2.snapshot(connection, spec['target_event_id'], meta['dataset'])
    result_path = run / name / 'result.json'
    measured = lab.read_json(result_path) if result_path.is_file() else {}
    checks = audit_checks(state, spec)
    checks.update(summary_available=bool(measured), thresholds_passed=measured.get('thresholds_passed') is True,
                  confirmed_responses=measured.get('confirmed') == spec['expected_confirmed'],
                  expected_rejections=measured.get('expected_rejected') == spec['request_count'] - spec['expected_confirmed'],
                  no_unknown_responses=measured.get('unknown_results') == 0)
    own = None
    if name == 'duplicate':
        session = lab.read_json(run / 'preparation/sessions.json')[0]
        own = mine_count(connection, spec['target_event_id'], session)
        checks['expected_user_has_one_registration'] = own == 1
    report = {'checked_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'case': name, 'db': state,
              'own_registration_count': own, 'checks': checks, 'all_checks_passed': all(checks.values())}
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    lab.write_new(run / f'verification-{name}-{stamp}.json', report)
    print(f"{name}: DB rows={state['rows']}, unique_users={state['distinct_users']}, counter={state['registered_count']}, "
          f"duplicates={state['duplicate_pairs']}; checks_passed={str(report['all_checks_passed']).lower()}", flush=True)
    return report['all_checks_passed']


def run_checks():
    run = latest()
    lab.require(not (run / 'started.json').exists(), 'run_already_started_use_verify_instead_of_repeating_posts')
    meta = lab.read_json(run / 'metadata.json')
    prepared = lab.read_json(run / 'preparation/result.json')
    sessions_file = run / 'preparation/sessions.json'
    lab.require(prepared['ready'] and prepared['sessions_sha256'] == sha(sessions_file), 'prepared_sessions_file_changed')
    lab.require(meta['load_script_sha256'] == sha(SCRIPT) and meta['runner_sha256'] == sha(Path(__file__))
                and meta['shared_runner_sha256'] == sha(Path(w1.__file__)), 'prepared_script_changed')
    connection, _ = w1.stack_preflight()
    lab.require(connection == lab.read_json(run / 'connection.json'), 'run_target_mismatch')
    dataset = lab.read_json(run / 'dataset.json')
    sessions = lab.read_json(sessions_file)
    check_sessions(sessions, 500 if 'capacity' in meta['cases'] else 1)
    for spec in meta['cases'].values():
        empty(w2.snapshot(connection, spec['target_event_id'], meta['dataset']), spec['capacity'])
    lab.write_new(run / 'started.json', {'started_at_utc': dt.datetime.now(dt.timezone.utc).isoformat()})
    for name, spec in meta['cases'].items():
        check_sessions(sessions, 500 if name == 'capacity' else 1)
        code = w1.phase(run, name, 60, argparse.Namespace(rps=0), connection, dataset, script=SCRIPT,
                        config_extra={'case_name': name, 'target_event_id': spec['target_event_id'],
                                      'request_count': spec['request_count'], 'expected_confirmed': spec['expected_confirmed'],
                                      'expected_code': spec['expected_code'],
                                      'run_description': f"{spec['request_count']} concurrent requests, one attempt each; correctness check"},
                        extra_env={'W2_SESSIONS': sessions_file.as_posix()}, sample_interval=.5)
        passed = verify_case(run, name)
        if code or not passed:
            print('STOP: case did not pass; preserve results and use verify. No POST retry.', flush=True)
            return 1
    print('FINISHED: both requested correctness checks passed; all synthetic registrations preserved.', flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--case', choices=['all', 'capacity', 'duplicate'], default='all')
    prep.add_argument('--confirm-login', action='store_true', required=True)
    commands.add_parser('run').add_argument('--confirm-write', action='store_true', required=True)
    commands.add_parser('verify')
    args = parser.parse_args()
    try:
        if args.command == 'prepare':
            prepare(args.case)
            return 0
        if args.command == 'verify':
            run = latest()
            return 0 if all([verify_case(run, name) for name in lab.read_json(run / 'metadata.json')['cases']]) else 1
        return run_checks()
    except KeyboardInterrupt:
        print('STOP: interrupted; preserve results and use verify. No POST retry.', file=sys.stderr)
        return 1
    except Exception as exc:
        label = str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__
        print('STOP: ' + label + '; private diagnostics suppressed. No automatic POST retry.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
