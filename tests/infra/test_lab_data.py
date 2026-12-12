"""Data preparation safety without contacting AWS or a deployed application."""

import contextlib
import datetime as dt
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('lab_data', ROOT / 'scripts/data/prepare_lab_data.py')
data = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(data)


class LabDataTest(unittest.TestCase):
    def test_event_windows_and_special_capacities(self):
        anchor = dt.datetime(2026, 12, 11, tzinfo=dt.timezone.utc)
        events = [data.event_payload('loadtest', n, anchor) for n in range(1, 21)]
        self.assertEqual(len({event['title'] for event in events}), 20)
        self.assertEqual(events[18]['capacity'], 1000)
        self.assertEqual(events[19]['capacity'], 50)
        for event in events:
            parse = lambda key: dt.datetime.fromisoformat(event[key].replace('Z', '+00:00'))
            self.assertLess(parse('registrationOpensAt'), anchor)
            self.assertLess(anchor, parse('registrationClosesAt'))
            self.assertLessEqual(parse('registrationClosesAt'), parse('startsAt'))
            self.assertLess(parse('startsAt'), parse('endsAt'))

    def test_existing_credentials_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'credentials.json'
            data.write_new(path, {'password': 'synthetic-original'})
            with self.assertRaises(FileExistsError):
                data.write_new(path, {'password': 'synthetic-replacement'})
            self.assertEqual(data.read_json(path)['password'], 'synthetic-original')

    def test_http_post_timeout_is_not_retried_or_disclosed(self):
        client = data.Client('http://synthetic.example')
        client.csrf = {'headerName': 'X-CSRF-TOKEN', 'token': 'synthetic-csrf'}
        with patch.object(client.opener, 'open', side_effect=TimeoutError('private-host synthetic-password')) as call:
            with self.assertRaises(data.DataError) as caught:
                client.request('POST', '/api/auth/signup', {'password': 'synthetic-password'})
        self.assertEqual(call.call_count, 1)
        self.assertEqual(str(caught.exception), 'http_transport_failed_no_automatic_post_retry')

    def test_cross_origin_redirect_does_not_forward_credentials(self):
        self.assertIsNone(data.NoRedirect().redirect_request(None, None, 307, '', {}, 'http://other.example'))

    def test_conflict_only_reuses_matching_account_identity(self):
        with patch.object(data.Client, 'refresh_csrf'), \
                patch.object(data.Client, 'request', return_value=(409, {'code': 'LOGIN_ID_DUPLICATED'})), \
                patch.object(data.Client, 'login', return_value={'loginId': 'loadtest_admin', 'nickname': 'unrelated'}):
            with self.assertRaisesRegex(data.DataError, '^existing_account_identity_mismatch$'):
                data.ensure_account('http://synthetic.example', 'loadtest_admin', 'synthetic-password', '가상실험관리자')

    def test_sql_password_is_only_passed_in_child_environment(self):
        connection = {'region': 'ap-northeast-2', 'db_host': 'synthetic.rds.amazonaws.com',
                      'app_secret_arn': 'synthetic-secret-reference'}
        secret = {'SecretString': json.dumps({'DB_USERNAME': 'event_app', 'DB_PASSWORD': 'synthetic-password-private'})}
        with patch.object(data, 'aws', return_value=secret), patch.object(data, 'tool', return_value='psql'), \
                patch.object(data, 'execute', return_value='{"users":3000,"admins":1,"tls":true}') as call:
            result = data.seed_users({'connection': connection, 'prefix': 'loadtest', 'users': 3000},
                                     {'id': 'synthetic-admin-id'}, {'id': 'synthetic-member-id'})
        self.assertEqual(result['users'], 3000)
        self.assertNotIn('synthetic-password-private', repr(call.call_args.args))
        self.assertNotIn('synthetic-password-private', call.call_args.kwargs['input_text'])
        env = call.call_args.kwargs['env']
        self.assertEqual(env['PGHOSTADDR'], '127.0.0.1')
        self.assertEqual(env['PGHOST'], connection['db_host'])
        self.assertEqual(env['PGSSLMODE'], 'verify-full')
        self.assertEqual(env['PGUSER'], 'event_app')
        self.assertEqual(env['PGPASSWORD'], 'synthetic-password-private')

    def test_cli_does_not_write_without_confirmation(self):
        with patch.object(data.sys, 'argv', ['prepare_lab_data.py', 'seed']), \
                patch.object(data, 'seed') as seed, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                data.main()
        seed.assert_not_called()

    def test_database_failure_discloses_only_fixed_guard(self):
        result = subprocess.CompletedProcess([], 3, b'', b'ERROR: LAB_SEED_EXISTING_USER_MISMATCH\nprivate-host synthetic-password')
        with patch.object(data.subprocess, 'run', return_value=result):
            with self.assertRaises(data.DataError) as caught:
                data.execute(['psql'])
        self.assertEqual(str(caught.exception), 'LAB_SEED_EXISTING_USER_MISMATCH')


if __name__ == '__main__':
    unittest.main()
