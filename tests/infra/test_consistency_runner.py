"""Correctness-test state guards; no live registration calls."""

import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('consistency_runner', ROOT / 'scripts/load/run_consistency.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class ConsistencyTest(unittest.TestCase):
    def test_commands_require_explicit_login_or_write_flag(self):
        for command in ('prepare', 'run'):
            with self.subTest(command=command), patch.object(runner.sys, 'argv', ['run_consistency.py',command]), \
                    patch.object(runner,'prepare') as prepare, patch.object(runner,'run_checks') as run, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):runner.main()
                prepare.assert_not_called();run.assert_not_called()

    def test_duplicate_sessions_are_rejected(self):
        sessions=[{'user_id':'synthetic-same','expires_at':time.time()+1000}]*500
        with self.assertRaisesRegex(runner.lab.DataError,'^distinct_prepared_users_required$'):
            runner.check_sessions(sessions,500)

    def test_expired_session_stops_before_writes(self):
        with self.assertRaisesRegex(runner.lab.DataError,'^prepared_sessions_expired$'):
            runner.check_sessions([{'user_id':'synthetic','expires_at':time.time()-1}],1)

    def test_nonempty_event_is_not_silently_reset(self):
        state={'capacity':50,'rows':1,'registered_count':1,'duplicate_pairs':0,'unexpected_users':0}
        with self.assertRaisesRegex(runner.lab.DataError,'^case_requires_untouched_empty_event$'):
            runner.empty(state,50)

    def test_started_marker_prevents_a_second_post_burst(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory);(path/'started.json').write_text('{}')
            with patch.object(runner,'latest',return_value=path),patch.object(runner.w1,'stack_preflight') as before:
                with self.assertRaisesRegex(runner.lab.DataError,'^run_already_started_use_verify_instead_of_repeating_posts$'):
                    runner.run_checks()
                before.assert_not_called()

    def test_counter_and_capacity_mismatch_are_not_accepted(self):
        spec={'expected_confirmed':50,'capacity':50}
        state={'rows':50,'registered_count':50,'distinct_users':50,'duplicate_pairs':0,'unexpected_users':0,'capacity':50,'tls':True}
        self.assertTrue(all(runner.audit_checks(state,spec).values()))
        self.assertFalse(runner.audit_checks({**state,'registered_count':51},spec)['counter_matches'])
        self.assertFalse(runner.audit_checks({**state,'rows':51},spec)['no_overbooking'])
        self.assertFalse(runner.audit_checks({**state,'unexpected_users':1},spec)['no_unexpected_users'])

    def test_one_user_duplicate_case_requires_one_row(self):
        spec={'expected_confirmed':1,'capacity':1000}
        state={'rows':1,'registered_count':1,'distinct_users':1,'duplicate_pairs':0,'unexpected_users':0,'capacity':1000,'tls':True}
        self.assertTrue(all(runner.audit_checks(state,spec).values()))
        self.assertFalse(runner.audit_checks({**state,'rows':20},spec)['expected_rows'])


if __name__ == '__main__':unittest.main()
