"""Reviewed plan, single-attempt writes and recovery metrics without cloud access."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('recovery_run_test', ROOT / 'scripts/recovery/run_recovery.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class RecoveryRunTest(unittest.TestCase):
    def test_aws_log_output_uses_utf8_despite_windows_locale_setting(self):
        payload = {'events': [{'message': '복구 로그: 가상 데이터 확인'}]}
        text = json.dumps(payload, ensure_ascii=False)
        with self.assertRaises(UnicodeDecodeError):
            text.encode('cp949').decode('utf-8-sig')
        calls = []
        def cli(*args, **kwargs):
            calls.append(kwargs['env'])
            encoding = 'utf-8' if kwargs['env'].get('AWS_CLI_OUTPUT_ENCODING') == 'UTF-8' else 'cp949'
            return SimpleNamespace(returncode=0, stdout=text.encode(encoding))
        with patch.dict(os.environ, {'AWS_CLI_OUTPUT_ENCODING': 'CP949'}), patch.object(runner.s1.subprocess, 'run', side_effect=cli):
            self.assertEqual(runner.s1.aws({'region': 'ap-northeast-2'}, 'logs', 'get-log-events'), payload)
            self.assertEqual(runner.lab.aws('ap-northeast-2', 'logs', 'get-log-events'), payload)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(x['AWS_CLI_OUTPUT_ENCODING'] == 'UTF-8' for x in calls))

    def test_terraform_subprocess_environment_also_pins_cli_output_encoding(self):
        with patch.dict(os.environ, {'AWS_CLI_OUTPUT_ENCODING': 'CP949'}):
            self.assertEqual(runner.planner.environment()['AWS_CLI_OUTPUT_ENCODING'], 'UTF-8')

    def test_run_requires_apply_and_marker_permissions_before_execution(self):
        for args in (['run'], ['run', '--confirm-apply'], ['run', '--confirm-marker-write']):
            with patch.object(runner.sys, 'argv', ['run_recovery.py', *args]), patch.object(runner, 'run') as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    runner.main()
                run.assert_not_called()

    def test_verify_defaults_to_no_new_business_write(self):
        with patch.object(runner.sys, 'argv', ['run_recovery.py', 'verify']), patch.object(runner, 'verify', return_value=0) as verify:
            self.assertEqual(runner.main(), 0)
            verify.assert_called_once_with(False, wait_seconds=60)

    def test_existing_incident_stops_before_cloud_calls_or_reapply(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory); (folder / 'incident.json').write_text('{}')
            with patch.object(runner, 'WORK', folder), patch.object(runner, 'reviewed') as reviewed:
                with self.assertRaisesRegex(runner.lab.DataError, 'do_not_reapply'):
                    runner.run()
                reviewed.assert_not_called()

    def test_tampered_saved_plan_stops_before_live_target_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'recovery-preparation.json').write_text(json.dumps({'plan_sha256': 'a' * 64, 'inputs_file': 'input.json', 'inputs_sha256': 'b' * 64, 'backend_sha256': 'c' * 64}))
            (folder / 'plan-review.json').write_text(json.dumps({'all_checks_passed': True, 'plan_sha256': 'a' * 64}))
            (folder / 'recovery.tfplan').write_text('changed')
            with patch.object(runner, 'WORK', folder), patch.object(runner.lab, 'current_stack') as live:
                with self.assertRaisesRegex(runner.lab.DataError, 'hash_changed'):
                    runner.reviewed()
                live.assert_not_called()

    def test_counter_increment_preserves_original(self):
        original = {'e': {'capacity': 3, 'registeredCount': 1, 'remaining': 2}}
        result = runner.increment(original, 'e')
        self.assertEqual(original['e']['registeredCount'], 1)
        self.assertEqual(result['e'], {'capacity': 3, 'registeredCount': 2, 'remaining': 1})

    def audit_fixture(self):
        audit = {'tls': True, 'cohort_users': 3001, 'users_total': 3001, 'events_total': 20,
                 'registrations_total': 670, 'counter_total': 670, 'marker_rows': [{'id': 'before'}, {'id': 'plan'}],
                 'counter_mismatches': 0, 'capacity_exceeded': 0, 'duplicate_pairs': 0, 'orphan_rows': 0}
        context = {'dataset': {'users': 3000, 'admins': 1, 'events': [{}] * 20}}
        prep = {'expected_restored_counters': {'e': {'registeredCount': 670}}, 'expected_before_markers': ['before', 'plan']}
        return audit, context, prep, {'registration_id': 'after'}

    def test_sql_audit_includes_admin_and_requires_exact_markers_and_integrity(self):
        audit, context, prep, after = self.audit_fixture()
        self.assertTrue(all(runner.audit_checks(audit, context, prep, after).values()))
        for key in ('duplicate_pairs', 'counter_mismatches', 'capacity_exceeded', 'orphan_rows'):
            self.assertFalse(all(runner.audit_checks({**audit, key: 1}, context, prep, after).values()))
        audit['marker_rows'].append({'id': 'after'})
        self.assertFalse(runner.audit_checks(audit, context, prep, after)['before_markers_present_after_marker_absent'])

    def test_rpo_uses_restored_marker_and_negative_clock_order_is_rejected(self):
        self.assertEqual(runner.seconds('2026-12-12T15:31:00Z', '2026-12-12T15:15:00+00:00'), 960)
        with self.assertRaises(runner.lab.DataError):
            runner.seconds('2026-12-12T15:00:00Z', '2026-12-12T15:15:00Z')

    def test_apply_failure_is_recorded_once_without_automatic_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            process = Mock(stdout=iter([b'Error: synthetic test failure\n']), returncode=1)
            process.poll.return_value = 1
            with patch.object(runner, 'WORK', Path(directory)), patch.object(runner.subprocess, 'Popen', return_value=process) as popen, contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(runner.lab.DataError, 'do_not_repeat_apply'):
                    runner.apply_plan()
                self.assertEqual(popen.call_count, 1)
                record = runner.lab.read_json(Path(directory) / 'apply-result.json')
                self.assertEqual(record['exit_code'], 1)
                self.assertFalse(record['automatic_retry'])

    def test_failed_sql_audit_never_runs_business_write_probe(self):
        audit, context, prep, after = self.audit_fixture()
        context['connection'] = {'account': 'synthetic'}
        prep['plan_sha256'] = 'synthetic'
        audit['duplicate_pairs'] = 1
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'incident.json').write_text(json.dumps({'plan_sha256': 'synthetic'}))
            (folder / 'marker-after.json').write_text(json.dumps(after))
            with patch.object(runner, 'WORK', folder), patch.object(runner, 'reviewed', return_value=(context, prep, {})), \
                    patch.object(runner.lab, 'current_stack', return_value=context['connection']), \
                    patch.object(runner, 'outputs', return_value={}), patch.object(runner, 'observe', return_value={'audit': audit}), \
                    patch.object(runner, 'business_checks') as business:
                with self.assertRaisesRegex(runner.lab.DataError, 'sql_audit_failed'):
                    runner.verify(True)
                business.assert_not_called()

    def test_goal_failure_is_preserved_in_json_and_html(self):
        result = {'functional_checks_passed': True, 'rpo_marker_gap_seconds': 960, 'rto_seconds': 1200,
                  'targets': {'rpo_within_900_seconds': False, 'rto_within_1800_seconds': True},
                  'all_checks_passed': False, 'checks': {'source_preserved': True},
                  'incident_at_utc': '2026-12-12T15:31:00Z', 'verified_at_utc': '2026-12-12T15:51:00Z',
                  'last_restored_marker_at_utc': '2026-12-12T15:15:00Z'}
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(directory)
            with patch.object(runner, 'WORK', folder):
                runner.save_result(result)
            saved = runner.lab.read_json(next(folder.glob('verification-*.json')))
            self.assertFalse(saved['all_checks_passed'])
            self.assertIn('960', (folder / 'backup-recovery-report.html').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
