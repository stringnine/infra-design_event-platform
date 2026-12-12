"""Booking test guards and secret handling without live login, AWS, or DB writes."""

import base64
import contextlib
import http.cookiejar
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('booking_runner', ROOT / 'scripts/load/run_w2.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class BookingRunnerTest(unittest.TestCase):
    def test_login_and_write_require_explicit_flags(self):
        for command in ('prepare', 'run'):
            with self.subTest(command=command), patch.object(runner.sys, 'argv', ['run_w2.py', command]), \
                    patch.object(runner, 'prepare') as prepare, patch.object(runner, 'run_load') as run, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    runner.main()
                prepare.assert_not_called()
                run.assert_not_called()

    def test_expired_sessions_stop_before_measurement(self):
        sessions = [{'user_id': str(uuid.uuid4()), 'expires_at': time.time() + 30} for _ in range(500)]
        with self.assertRaisesRegex(runner.lab.DataError, '^prepared_sessions_expired_prepare_again$'):
            runner.validate_sessions(sessions)

    def test_duplicate_users_cannot_be_reused_for_multiple_bookings(self):
        sessions = [{'user_id': 'synthetic-same-user', 'expires_at': time.time() + 1000}] * 500
        with self.assertRaisesRegex(runner.lab.DataError, '^five_hundred_distinct_sessions_required$'):
            runner.validate_sessions(sessions)

    def test_existing_started_marker_prevents_duplicate_post_run(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            (run / 'started.json').write_text('{}')
            with patch.object(runner, 'latest', return_value=run), patch.object(runner.w1, 'preflight') as before:
                with self.assertRaisesRegex(runner.lab.DataError, '^run_already_started_do_not_repeat_posts_use_verify$'):
                    runner.run_load()
                before.assert_not_called()

    def test_nonempty_event_is_not_reset_or_accepted(self):
        state = {'capacity':1000,'registered_count':1,'rows':1,'duplicate_pairs':0,'unexpected_users':0}
        with self.assertRaisesRegex(runner.lab.DataError, '^fresh_empty_booking_event_required$'):
            runner.check_empty(state)

    def test_login_preparation_has_separate_cooldown(self):
        with patch.object(runner.time, 'time', return_value=1010), patch.object(runner.time, 'sleep') as sleep, \
                contextlib.redirect_stdout(io.StringIO()):
            delay = runner.cooldown({'ended_at_utc':'1970-01-01T00:16:40+00:00'})
        self.assertEqual(delay, 50)
        sleep.assert_called_once_with(50)

    def test_actual_spring_cookie_header_and_masked_csrf_are_preserved(self):
        user_id = str(uuid.uuid4())
        payload = base64.urlsafe_b64encode(json.dumps({'sub':user_id,'role':'USER','exp':time.time()+1000}).encode()).decode().rstrip('=')
        token = 'synthetic-header.' + payload + '.synthetic-signature'
        client = runner.lab.Client('http://synthetic.example')
        processor = next(h for h in client.opener.handlers if isinstance(h, urllib.request.HTTPCookieProcessor))
        for name,value in [('EVENT_ACCESS_TOKEN',token),('EVENT_CSRF','synthetic-raw-csrf')]:
            processor.cookiejar.set_cookie(http.cookiejar.Cookie(0,name,value,None,False,'synthetic.example',False,False,
                '/api',True,False,None,True,None,None,{},False))
        client.csrf = {'headerName':'X-XSRF-TOKEN','token':'synthetic-masked-csrf'}
        result = runner.session_from_client(client, {'id':user_id})
        self.assertEqual(result['csrf_header'], 'X-XSRF-TOKEN')
        self.assertEqual(result['csrf_token'], 'synthetic-masked-csrf')
        self.assertIn('EVENT_CSRF=synthetic-raw-csrf', result['cookie'])
        self.assertIn('EVENT_ACCESS_TOKEN='+token, result['cookie'])

    def test_db_audit_is_readonly_and_password_stays_out_of_arguments(self):
        connection={'region':'ap-northeast-2','db_host':'synthetic.rds.amazonaws.com','app_secret_arn':'synthetic-reference'}
        secret={'SecretString':json.dumps({'DB_USERNAME':'event_app','DB_PASSWORD':'synthetic-private-db-password'})}
        response={'capacity':1000,'registered_count':0,'rows':0,'distinct_users':0,'duplicate_pairs':0,'unexpected_users':0,'tls':True}
        with patch.object(runner.lab, 'aws', return_value=secret), patch.object(runner.lab, 'tool', return_value='psql'), \
                patch.object(runner.lab, 'execute', return_value=json.dumps(response)) as command:
            runner.snapshot(connection, str(uuid.uuid4()), 'loadtest')
        self.assertNotIn('synthetic-private-db-password', repr(command.call_args.args))
        self.assertNotIn('synthetic-private-db-password', command.call_args.kwargs['input_text'])
        self.assertIn('BEGIN READ ONLY;', command.call_args.kwargs['input_text'])
        env=command.call_args.kwargs['env']
        self.assertEqual(env['PGSSLMODE'],'verify-full')
        self.assertEqual(env['PGHOSTADDR'],'127.0.0.1')
        self.assertEqual(env['PGUSER'],'event_app')

    def test_missing_measurement_summary_still_saves_db_audit(self):
        connection={'synthetic':'connection'}
        state={'capacity':1000,'registered_count':2,'rows':2,'distinct_users':2,'duplicate_pairs':0,'unexpected_users':0,'tls':True}
        with tempfile.TemporaryDirectory() as directory:
            run=Path(directory)
            (run/'connection.json').write_text(json.dumps(connection))
            (run/'metadata.json').write_text(json.dumps({'event_id':str(uuid.uuid4()),'dataset':'loadtest'}))
            with patch.object(runner.lab,'current_stack',return_value=connection), \
                    patch.object(runner,'snapshot',return_value=state), contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(runner.verify(run))
            files=list(run.glob('verification-*.json'))
            self.assertEqual(len(files),1)
            saved=json.loads(files[0].read_text())
            self.assertEqual(saved['db']['rows'],2)
            self.assertFalse(saved['checks']['measurement_summary_available'])


if __name__ == '__main__':
    unittest.main()
