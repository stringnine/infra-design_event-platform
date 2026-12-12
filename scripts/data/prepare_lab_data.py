"""Prepare synthetic lab data; AWS/DB writes require an explicit operator command."""

import argparse
import datetime as dt
import http.cookiejar
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / '.local'
WORK = LOCAL / 'load-data'
SQL = Path(__file__).with_name('seed_users.sql')


class DataError(Exception):
    """Only fixed, non-sensitive diagnostic labels may reach the terminal."""


def require(condition, label):
    if not condition:
        raise DataError(label)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write_new(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w', encoding='utf-8') as target:
        json.dump(data, target, ensure_ascii=False, indent=2)
        target.write('\n')


def execute(arguments, *, env=None, input_text=None):
    result = subprocess.run(arguments, cwd=ROOT, capture_output=True, env=env,
                            input=None if input_text is None else input_text.encode('utf-8'), timeout=120)
    if result.returncode:
        guard = re.search(rb'LAB_SEED_(?:INVALID_INPUT|ADMIN_MISMATCH|MEMBER_MISMATCH|EXISTING_USER_MISMATCH|COUNT_MISMATCH)\b', result.stderr)
        state = re.search(rb'(?:ERROR|FATAL):\s+([A-Z0-9]{5}):', result.stderr)
        if guard:
            raise DataError(guard.group().decode('ascii'))
        suffix = '_sqlstate_' + state.group(1).decode('ascii') if state else ''
        raise DataError('command_failed_private_diagnostics_suppressed' + suffix)
    return result.stdout.decode('utf-8-sig')


def aws(region, *arguments):
    return json.loads(execute(['aws', '--region', region, '--no-cli-pager', *arguments, '--output', 'json'],
                             env={**os.environ, 'AWS_PAGER': '', 'AWS_CLI_AUTO_PROMPT': 'off',
                                  'AWS_CLI_OUTPUT_ENCODING': 'UTF-8'}))


def current_stack():
    previous = read_json(LOCAL / 'lab-runtime-preparation.json')
    region, account = previous['region'], previous['account']
    require(aws(region, 'sts', 'get-caller-identity')['Account'] == account, 'unexpected_aws_account')
    env = dict(os.environ)
    env.pop('TF_DATA_DIR', None)
    raw = json.loads(execute(['terraform', '-chdir=infra/terraform/environments/lab', 'output', '-json'], env=env))
    values = {key: value['value'] for key, value in raw.items()}
    require(values['provision_only'] is False, 'application_mode_required')
    require(values['db_address'] == previous['db_host'], 'unexpected_rds_endpoint')
    target = urllib.parse.urlsplit(values['service_url'])
    require(target.scheme == 'http' and target.hostname == values['alb_dns_name']
            and re.fullmatch(r'[a-z0-9.-]+\.elb\.amazonaws\.com', target.hostname)
            and not target.username and not target.password and target.port is None
            and target.path == '' and not target.query and not target.fragment, 'restricted_http_alb_required')
    arn = (LOCAL / 'lab-secret-arn.txt').read_text(encoding='utf-8-sig').strip()
    require(arn == previous['app_secret_arn'] and arn.startswith(f'arn:aws:secretsmanager:{region}:{account}:secret:'),
            'unexpected_app_secret_reference')
    return {'account': account, 'region': region, 'base_url': values['service_url'],
            'asg_name': values['asg_name'], 'db_host': values['db_address'], 'app_secret_arn': arn}


def settings():
    data = read_json(WORK / 'settings.json')
    require(data['connection'] == current_stack(), 'saved_dataset_target_mismatch')
    return data


def tool(name, fallback):
    path = shutil.which(name) or fallback
    require(Path(path).is_file(), 'required_local_tool_missing_' + name)
    return str(path)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class Client:
    def __init__(self, base):
        self.base, self.csrf = base, None
        self.opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def request(self, method, path, data=None):
        require(path.startswith('/api/') and not path.startswith('//'), 'invalid_api_path')
        headers = {'Accept': 'application/json'}
        if data is not None:
            headers['Content-Type'] = 'application/json'
        if method == 'POST':
            require(self.csrf is not None, 'csrf_required')
            headers[self.csrf['headerName']] = self.csrf['token']
        body = None if data is None else json.dumps(data).encode('utf-8')
        request = urllib.request.Request(self.base + path, body, headers, method=method)
        try:
            with self.opener.open(request, timeout=30) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 409:
                return error.code, json.loads(error.read())
            raise DataError('http_status_' + str(error.code)) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise DataError('http_transport_failed_no_automatic_post_retry') from None

    def refresh_csrf(self):
        status, body = self.request('GET', '/api/auth/csrf')
        require(status == 200 and body.get('success'), 'csrf_fetch_failed')
        self.csrf = body['data']

    def login(self, login, password):
        self.refresh_csrf()
        status, body = self.request('POST', '/api/auth/login', {'loginId': login, 'password': password})
        require(status == 200 and body.get('success'), 'login_failed')
        self.refresh_csrf()
        return self.request('GET', '/api/auth/me')[1]['data']


def ensure_account(base, login, password, nickname):
    client = Client(base)
    client.refresh_csrf()
    status, body = client.request('POST', '/api/auth/signup', {'loginId': login, 'password': password, 'nickname': nickname})
    require(status == 201 or (status == 409 and body.get('code') == 'LOGIN_ID_DUPLICATED'), 'signup_failed')
    user = client.login(login, password)
    require(user['loginId'] == login and user['nickname'] == nickname, 'existing_account_identity_mismatch')
    return user


def event_payload(prefix, number, anchor):
    start = anchor + dt.timedelta(days=8, minutes=number)
    kinds = ['SEMINAR', 'LECTURE', 'HACKATHON', 'FESTIVAL', 'OTHER']
    names = ['대학 연합 기술 세미나', '클라우드 인프라 강연', '캠퍼스 연합 해커톤', '대학 연합 축제', '학생 교류 네트워킹']
    kind = (number - 1) % len(kinds)
    suffix = '신청 정합성 실험' if number == 20 else ('W2 신청 부하 실험' if number == 19 else names[kind])
    stamp = lambda value: value.isoformat().replace('+00:00', 'Z')
    return {'title': f'[LOAD:{prefix}:{number:02d}] {suffix}', 'category': kinds[kind],
            'organizer': '가상대학교 연합 준비위원회', 'targetAudience': '가상대학교 재학생',
            'startsAt': stamp(start), 'endsAt': stamp(start + dt.timedelta(hours=2)),
            'venue': '가상대학교 캠퍼스 행사장', 'registrationOpensAt': stamp(anchor - dt.timedelta(hours=1)),
            'registrationClosesAt': stamp(anchor + dt.timedelta(days=7)), 'capacity': 50 if number == 20 else 1000,
            'description': f'인프라 실험 전용 가상 행사. dataset={prefix}; slot={number:02d}. 실제 행사나 개인정보가 아닙니다.'}


def prepare(args):
    require(re.fullmatch(r'load[a-z0-9]{1,8}', args.prefix) and 1 <= args.users <= 10000, 'invalid_dataset_arguments')
    connection = current_stack()
    require((LOCAL / 'rds-ca.pem').is_file(), 'rds_ca_missing')
    tool('psql', 'C:/Program Files/PostgreSQL/17/bin/psql.exe')
    tool('session-manager-plugin', 'C:/Program Files/Amazon/SessionManagerPlugin/bin/session-manager-plugin.exe')
    WORK.mkdir(parents=True, exist_ok=True)
    path = WORK / 'settings.json'
    if path.exists():
        existing = read_json(path)
        require(existing['connection'] == connection and existing['prefix'] == args.prefix
                and existing['users'] == args.users, 'existing_dataset_settings_differ')
    else:
        write_new(path, {'connection': connection, 'prefix': args.prefix, 'users': args.users,
                         'anchor': dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()})
    auth = WORK / 'credentials.json'
    if not auth.exists():
        write_new(auth, {'admin_login': args.prefix + '_admin', 'admin_password': secrets.token_urlsafe(24),
                         'user_password': secrets.token_urlsafe(24)})
    print('PASS: lab target and local tools checked; private dataset files prepared; no DB writes.')


def tunnel():
    data = settings()
    connection = data['connection']
    groups = aws(connection['region'], 'autoscaling', 'describe-auto-scaling-groups',
                 '--auto-scaling-group-names', connection['asg_name'])['AutoScalingGroups']
    require(len(groups) == 1, 'asg_not_found')
    nodes = [i['InstanceId'] for i in groups[0]['Instances']
             if i['LifecycleState'] == 'InService' and i['HealthStatus'] == 'Healthy']
    require(nodes, 'healthy_app_node_required')
    node = nodes[0]
    info = aws(connection['region'], 'ssm', 'describe-instance-information', '--filters',
               f'Key=InstanceIds,Values={node}')['InstanceInformationList']
    require(len(info) == 1 and info[0]['PingStatus'] == 'Online', 'ssm_node_not_online')
    path = WORK / 'ssm-parameters.json'
    parameters = {'host': [connection['db_host']], 'portNumber': ['5432'], 'localPortNumber': ['15432']}
    if path.exists():
        require(read_json(path) == parameters, 'tunnel_parameters_mismatch')
    else:
        write_new(path, parameters)
    plugin = tool('session-manager-plugin', 'C:/Program Files/Amazon/SessionManagerPlugin/bin/session-manager-plugin.exe')
    print('Keep terminal A open; run the authorized DB task in terminal B.', flush=True)
    result = subprocess.run(['aws', '--region', connection['region'], '--no-cli-pager', 'ssm', 'start-session',
                             '--target', node, '--document-name', 'AWS-StartPortForwardingSessionToRemoteHost',
                             '--parameters', 'file://' + path.as_posix()], cwd=ROOT,
                            env={**os.environ, 'PATH': str(Path(plugin).parent) + os.pathsep + os.environ['PATH'], 'AWS_PAGER': ''})
    require(result.returncode == 0, 'ssm_tunnel_stopped')


def seed_users(data, admin, member):
    connection = data['connection']
    secret = aws(connection['region'], 'secretsmanager', 'get-secret-value',
                 '--secret-id', connection['app_secret_arn'])
    secret = json.loads(secret['SecretString'])
    require(secret.get('DB_USERNAME') == 'event_app' and len(secret.get('DB_PASSWORD', '')) >= 16, 'app_secret_schema_mismatch')
    env = {**os.environ, 'PGHOST': connection['db_host'], 'PGHOSTADDR': '127.0.0.1', 'PGPORT': '15432',
           'PGDATABASE': 'event_platform', 'PGUSER': 'event_app', 'PGPASSWORD': secret['DB_PASSWORD'],
           'PGSSLMODE': 'verify-full', 'PGSSLROOTCERT': str(LOCAL / 'rds-ca.pem'), 'PGCONNECT_TIMEOUT': '10',
           'PGCLIENTENCODING': 'UTF8', 'LAB_SEED_PREFIX': data['prefix'], 'LAB_SEED_COUNT': str(data['users']),
           'LAB_SEED_ADMIN_ID': admin['id'], 'LAB_SEED_MEMBER_ID': member['id']}
    psql = tool('psql', 'C:/Program Files/PostgreSQL/17/bin/psql.exe')
    result = execute([psql, '--no-psqlrc', '--no-password', '--quiet', '--tuples-only', '--no-align',
                      '--set=ON_ERROR_STOP=1', '--set=VERBOSITY=verbose'], env=env, input_text=SQL.read_text(encoding='utf-8'))
    counts = json.loads(result)
    require(counts == {'users': data['users'], 'admins': 1, 'tls': True}, 'seed_db_verification_failed')
    return counts


def seed():
    data = settings()
    anchor = dt.datetime.fromisoformat(data['anchor'])
    require(dt.datetime.now(dt.timezone.utc) < anchor + dt.timedelta(days=7), 'dataset_registration_window_expired')
    auth = read_json(WORK / 'credentials.json')
    base, prefix = data['connection']['base_url'], data['prefix']
    require(auth['admin_login'] == prefix + '_admin', 'admin_login_mismatch')
    admin = ensure_account(base, auth['admin_login'], auth['admin_password'], '가상실험관리자')
    member = ensure_account(base, prefix + '_u00001', auth['user_password'], '가상참가자00001')
    counts = seed_users(data, admin, member)
    client = Client(base)
    require(client.login(auth['admin_login'], auth['admin_password'])['role'] == 'ADMIN', 'admin_promotion_failed')
    catalog = []
    for page in range(200):
        status, body = client.request('GET', f'/api/admin/events?page={page}&size=50')
        require(status == 200 and body.get('success'), 'admin_event_listing_failed')
        catalog.extend(item['event'] for item in body['data']['items'])
        if page + 1 >= body['data']['totalPages']:
            break
    else:
        raise DataError('too_many_event_pages')
    events = []
    for number in range(1, 21):
        payload = event_payload(prefix, number, anchor)
        matches = [event for event in catalog if event['title'] == payload['title']]
        require(len(matches) <= 1, 'duplicate_dataset_event_title')
        if matches:
            event = client.request('GET', '/api/events/' + matches[0]['id'])[1]['data']
        else:
            status, body = client.request('POST', '/api/admin/events', payload)
            require(status == 201 and body.get('success'), 'event_creation_failed_no_automatic_retry')
            event = body['data']
        for key, expected in payload.items():
            actual = event.get(key)
            if key.endswith('At'):
                require(dt.datetime.fromisoformat(actual.replace('Z', '+00:00')) == dt.datetime.fromisoformat(expected.replace('Z', '+00:00')),
                        'existing_event_dates_mismatch')
            else:
                require(actual == expected, 'existing_event_content_mismatch')
        availability = client.request('GET', '/api/events/' + event['id'] + '/availability')[1]['data']
        events.append({'slot': number, 'id': event['id'], 'title': event['title'], 'capacity': event['capacity'],
                       'registered_count': availability['registeredCount'], 'status': availability['status']})
    # Sample login verifies the copied BCrypt hash through the actual deployed backend.
    last = prefix + '_u' + str(data['users']).zfill(5)
    require(Client(base).login(last, auth['user_password'])['role'] == 'USER', 'sample_user_login_failed')
    result = {'completed_at': dt.datetime.now(dt.timezone.utc).isoformat(), 'dataset': prefix,
              'anchor': data['anchor'], 'users': counts['users'], 'admins': counts['admins'],
              'events': events, 'tls_verify_full': True, 'sample_user_login': True,
              'initial_registrations_zero': all(item['registered_count'] == 0 for item in events),
              'w2_event_id': events[18]['id'], 'correctness_event_id': events[19]['id']}
    timestamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    write_new(WORK / f'result-{timestamp}.json', result)
    users_path = WORK / 'users.json'
    users = [{'loginId': prefix + '_u' + str(i).zfill(5), 'password': auth['user_password']}
             for i in range(1, data['users'] + 1)]
    if users_path.exists():
        require(read_json(users_path) == users, 'existing_load_credentials_differ')
    else:
        write_new(users_path, users)
    print(f"PASS: users={counts['users']}, admins=1, events=20; TLS verify-full and sample login passed.")
    print('Initial registrations zero: ' + str(result['initial_registrations_zero']).lower())
    if not result['initial_registrations_zero']:
        print('NOTE: existing registrations preserved; prepare a fresh event before another write experiment.')
    print('Private credentials and dataset result saved under .local/load-data/.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--prefix', default='loadv1')
    prep.add_argument('--users', type=int, default=3000)
    commands.add_parser('tunnel')
    write = commands.add_parser('seed')
    write.add_argument('--confirm-write', action='store_true', required=True)
    args = parser.parse_args()
    try:
        if args.command == 'prepare':
            prepare(args)
        elif args.command == 'tunnel':
            tunnel()
        else:
            seed()
    except KeyboardInterrupt:
        print('STOP: interrupted; existing data preserved.', file=sys.stderr)
        return 1
    except Exception as exc:
        label = str(exc) if isinstance(exc, DataError) else type(exc).__name__
        print('STOP: ' + label + '; private diagnostics suppressed.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
