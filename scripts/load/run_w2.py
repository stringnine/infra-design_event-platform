"""Operator W2: prepare 500 logins, send a bounded booking burst, audit the DB."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import hashlib
import http.cookiejar
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / '.local'
SPEC = importlib.util.spec_from_file_location('w1_support', Path(__file__).with_name('run_w1.py'))
w1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(w1)
lab = w1.lab
SCRIPT = ROOT / 'tests/load/w2-booking.js'
SQL = Path(__file__).with_name('verify_w2.sql')


def snapshot(connection, event_id, prefix):
    uuid.UUID(event_id)
    secret = lab.aws(connection['region'], 'secretsmanager', 'get-secret-value',
                     '--secret-id', connection['app_secret_arn'])
    secret = json.loads(secret['SecretString'])
    lab.require(secret.get('DB_USERNAME') == 'event_app' and len(secret.get('DB_PASSWORD', '')) >= 16,
                'app_secret_schema_mismatch')
    env = {**os.environ, 'PGHOST': connection['db_host'], 'PGHOSTADDR': '127.0.0.1', 'PGPORT': '15432',
           'PGDATABASE': 'event_platform', 'PGUSER': 'event_app', 'PGPASSWORD': secret['DB_PASSWORD'],
           'PGSSLMODE': 'verify-full', 'PGSSLROOTCERT': str(LOCAL / 'rds-ca.pem'), 'PGCONNECT_TIMEOUT': '10',
           'PGCLIENTENCODING': 'UTF8', 'LAB_W2_EVENT': event_id, 'LAB_W2_PREFIX': prefix, 'LAB_W2_USERS': '500'}
    psql = lab.tool('psql', 'C:/Program Files/PostgreSQL/17/bin/psql.exe')
    output = lab.execute([psql, '--no-psqlrc', '--no-password', '--quiet', '--tuples-only', '--no-align',
                          '--set=ON_ERROR_STOP=1', '--set=VERBOSITY=verbose'], env=env,
                         input_text=SQL.read_text(encoding='utf-8'))
    result = json.loads(output)
    lab.require(result.get('tls') is True, 'db_tls_required')
    return result


def check_empty(state):
    lab.require(state['capacity'] >= 1000 and state['registered_count'] == state['rows'] == 0
                and state['duplicate_pairs'] == state['unexpected_users'] == 0, 'fresh_empty_booking_event_required')


def session_from_client(client, user):
    processor = next(handler for handler in client.opener.handlers
                     if isinstance(handler, urllib.request.HTTPCookieProcessor))
    cookies = {cookie.name: cookie.value for cookie in processor.cookiejar
               if cookie.name in {'EVENT_ACCESS_TOKEN', 'EVENT_CSRF'}}
    lab.require(set(cookies) == {'EVENT_ACCESS_TOKEN', 'EVENT_CSRF'}
                and all(value and not any(char in value for char in ';\r\n') for value in cookies.values()),
                'required_auth_cookies_missing')
    payload = cookies['EVENT_ACCESS_TOKEN'].split('.')[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
    lab.require(claims['sub'] == user['id'] and claims['role'] == 'USER'
                and claims['exp'] > time.time() + 120, 'fresh_user_session_required')
    uuid.UUID(user['id'])
    lab.require(client.csrf['headerName'] in {'X-XSRF-TOKEN', 'X-CSRF-TOKEN'} and client.csrf['token']
                and not any(char in client.csrf['token'] for char in '\r\n'), 'csrf_schema_mismatch')
    return {'user_id': user['id'], 'cookie': '; '.join(f'{key}={value}' for key, value in cookies.items()),
            'csrf_header': client.csrf['headerName'], 'csrf_token': client.csrf['token'], 'expires_at': claims['exp']}


def validate_sessions(sessions):
    lab.require(len(sessions) == 500 and len({item['user_id'] for item in sessions}) == 500,
                'five_hundred_distinct_sessions_required')
    lab.require(all(item['expires_at'] > time.time() + 120 for item in sessions), 'prepared_sessions_expired_prepare_again')


def latest():
    paths = sorted((LOCAL / 'load-tests').glob('P0-W2-200rps-*'), key=lambda path: path.name)
    lab.require(paths, 'prepare_w2_first')
    return paths[-1]


def prepare():
    lab.require(w1.K6.is_file() and 'v2.4.0' in lab.execute([str(w1.K6), 'version']), 'pinned_k6_required')
    connection, source, dataset, group = w1.preflight()
    event_id = dataset['w2_event_id']
    lab.require(event_id == dataset['events'][18]['id'], 'dedicated_w2_event_mismatch')
    before = snapshot(connection, event_id, dataset['dataset'])
    check_empty(before)
    credentials = lab.read_json(LOCAL / 'load-data/users.json')[:500]
    lab.require(len(credentials) == 500 and all(item['loginId'] == dataset['dataset'] + '_u' + str(i + 1).zfill(5)
                for i, item in enumerate(credentials)), 'synthetic_user_range_mismatch')
    timestamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    run = LOCAL / 'load-tests' / f'P0-W2-200rps-{timestamp}'
    (run / 'preparation').mkdir(parents=True)
    release = lab.read_json(LOCAL / 'lab-release.json')
    metadata = {'profile': 'P0', 'workload': 'W2', 'target_rps': 200, 'measurement_seconds': 10,
                'booking_users': 500, 'dataset': dataset['dataset'], 'event_id': event_id,
                'load_script_sha256': hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
                'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'shared_runner_sha256': hashlib.sha256(Path(w1.__file__).read_bytes()).hexdigest(),
                'dataset_result_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                'app_bundle_sha256': release['bundle_sha256'], 'k6_version': lab.execute([str(w1.K6), 'version']).strip(),
                'launch_template_version': group['Instances'][0].get('LaunchTemplate', {}).get('Version'),
                'git_revision': lab.execute(['git', 'rev-parse', 'HEAD']).strip(),
                'git_worktree_dirty': bool(lab.execute(['git', 'status', '--porcelain']).strip()),
                'request_mix': {'list': .125, 'detail': .125, 'availability': .5, 'booking': .25},
                'booking_p95_1s': 'Existing proposal, reference only; not an adopted pass/fail threshold.',
                'measurement_reauthentication': False, 'automatic_post_retry': False}
    metadata['preparation_cooldown_seconds'] = 60
    lab.write_new(run / 'metadata.json', metadata)
    lab.write_new(run / 'connection.json', connection)
    lab.write_new(run / 'dataset.json', dataset)
    lab.write_new(run / 'preparation/db-before.json', before)
    lock = threading.Lock()
    counts = {'GET': 0, 'POST': 0}
    class CountedClient(lab.Client):
        def request(self, method, path, data=None):
            with lock:
                counts[method] += 1
            return super().request(method, path, data)
    def login(item):
        client = CountedClient(connection['base_url'])
        user = client.login(item['loginId'], item['password'])
        lab.require(user['loginId'] == item['loginId'] and user['role'] == 'USER', 'user_identity_mismatch')
        return session_from_client(client, user)
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    clock = time.monotonic()
    sessions = []
    ready = False
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            for start in range(0, 500, 2):
                sessions.extend(pool.map(login, credentials[start:start + 2]))
                if len(sessions) % 50 == 0:
                    print(f'Prepared {len(sessions)}/500 login sessions; measurement has not started.', flush=True)
        validate_sessions(sessions)
        lab.write_new(run / 'preparation/sessions.json', sessions)
        ready = True
    finally:
        lab.write_new(run / 'preparation/result.json', {'started_at_utc': started,
                      'ended_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                      'elapsed_seconds': time.monotonic() - clock, 'prepared_sessions': len(sessions),
                      'http_requests': counts, 'ready': ready, 'registration_posts': 0,
                      'sessions_sha256': hashlib.sha256((run / 'preparation/sessions.json').read_bytes()).hexdigest() if ready else None})
    print('PASS: 500 distinct USER sessions prepared; no booking requests sent.', flush=True)
    print('Run folder: .local/load-tests/' + run.name, flush=True)


def audit_checks(state):
    return {'rows_500': state['rows'] == 500, 'distinct_users_500': state['distinct_users'] == 500,
            'counter_500': state['registered_count'] == 500, 'no_duplicates': state['duplicate_pairs'] == 0,
            'only_expected_users': state['unexpected_users'] == 0, 'capacity_not_exceeded': state['rows'] <= state['capacity'],
            'tls': state['tls'] is True}


def cooldown(prepared):
    finished = dt.datetime.fromisoformat(prepared['ended_at_utc']).timestamp()
    delay = min(60, max(0, 60 - (time.time() - finished)))
    if delay:
        print(f'Waiting {delay:.0f}s to separate login preparation from the booking measurement.', flush=True)
        time.sleep(delay)
    return delay


def verify(run):
    connection = lab.read_json(run / 'connection.json')
    lab.require(connection == lab.current_stack(), 'run_target_mismatch')
    meta = lab.read_json(run / 'metadata.json')
    state = snapshot(connection, meta['event_id'], meta['dataset'])
    measured_path = run / 'measurement/result.json'
    measured = lab.read_json(measured_path) if measured_path.is_file() else {}
    checks = audit_checks(state)
    checks.update(measurement_summary_available=bool(measured),
                  booking_201_count_500=measured.get('booking_confirmed') == 500,
                  measured_booking_count_500=measured.get('apis', {}).get('booking', {}).get('requests') == 500,
                  no_unresolved_transport=measured.get('booking_unknown') == 0,
                  load_thresholds=measured.get('thresholds_passed') is True)
    verdict = {'checked_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'db': state,
               'checks': checks, 'all_checks_passed': all(checks.values()),
               'note': 'No automatic booking retry or deletion. Missing responses do not prove missing DB writes.'}
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    lab.write_new(run / f'verification-{stamp}.json', verdict)
    print(f"DB: rows={state['rows']}, distinct_users={state['distinct_users']}, counter={state['registered_count']}, "
          f"duplicates={state['duplicate_pairs']}, unexpected_users={state['unexpected_users']}", flush=True)
    print('W2 overall checks passed: ' + str(verdict['all_checks_passed']).lower(), flush=True)
    return verdict['all_checks_passed']


def run_load():
    run = latest()
    lab.require(not (run / 'started.json').exists(), 'run_already_started_do_not_repeat_posts_use_verify')
    prepared = lab.read_json(run / 'preparation/result.json')
    lab.require(prepared['ready'], 'session_preparation_not_complete')
    lab.require(prepared['sessions_sha256'] == hashlib.sha256((run / 'preparation/sessions.json').read_bytes()).hexdigest(),
                'prepared_sessions_file_changed')
    sessions = lab.read_json(run / 'preparation/sessions.json')
    validate_sessions(sessions)
    meta = lab.read_json(run / 'metadata.json')
    lab.require(meta['load_script_sha256'] == hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
                and meta['runner_sha256'] == hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
                and meta['shared_runner_sha256'] == hashlib.sha256(Path(w1.__file__).read_bytes()).hexdigest(), 'prepared_script_changed')
    paused = cooldown(prepared)
    connection, _, dataset, _ = w1.preflight()
    lab.require(connection == lab.read_json(run / 'connection.json') and dataset['w2_event_id'] == meta['event_id'], 'run_target_mismatch')
    before = snapshot(connection, meta['event_id'], meta['dataset'])
    check_empty(before)
    validate_sessions(sessions)
    lab.write_new(run / 'started.json', {'started_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                                       'booking_count': 500, 'event_state_before': before,
                                       'preparation_cooldown_wait_seconds': paused})
    code = w1.phase(run, 'measurement', 10, argparse.Namespace(rps=200), connection, dataset,
                    script=SCRIPT, config_extra={'target_event_id': meta['event_id'], 'booking_count': 500},
                    extra_env={'W2_SESSIONS': (run / 'preparation/sessions.json').as_posix()}, sample_interval=.5)
    print('Checking persisted DB rows and the capacity counter through the SSM tunnel.', flush=True)
    passed = verify(run)
    print('FINISHED: W2 results preserved. Existing bookings remain; no cleanup performed.', flush=True)
    return 0 if code == 0 and passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('prepare').add_argument('--confirm-login', action='store_true', required=True)
    commands.add_parser('run').add_argument('--confirm-write', action='store_true', required=True)
    commands.add_parser('verify')
    args = parser.parse_args()
    try:
        if args.command == 'prepare':
            prepare()
            return 0
        if args.command == 'verify':
            return 0 if verify(latest()) else 1
        return run_load()
    except KeyboardInterrupt:
        print('STOP: interrupted; never repeat a booking run. Preserve evidence and use verify.', file=sys.stderr)
        return 1
    except Exception as exc:
        label = str(exc) if isinstance(exc, lab.DataError) else type(exc).__name__
        print('STOP: ' + label + '; private diagnostics suppressed. No automatic POST retry.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
