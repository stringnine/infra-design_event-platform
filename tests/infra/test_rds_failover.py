"""RDS one-shot fault, uncertain POST reconciliation and uncached recovery; no live services."""

import contextlib
import argparse
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import urllib.error

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('rds_fault_test', ROOT / 'scripts/load/run_rds_failover.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class RDSFailoverTest(unittest.TestCase):
    def test_both_fault_and_write_approval_are_required(self):
        for flags in ([], ['--confirm-write'], ['--confirm-db-failover']):
            with patch.object(runner.sys, 'argv', ['run_rds_failover.py', 'run', *flags]), \
                    patch.object(runner, 'run') as start, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    runner.main()
                start.assert_not_called()

    def test_uncertain_fault_response_is_not_retried_and_intent_blocks_repeat(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            with patch.object(runner.s1, 'aws', side_effect=RuntimeError('synthetic')) as send, \
                    contextlib.redirect_stdout(io.StringIO()):
                runner.send_fault({'asg_name': 'synthetic'}, folder, 60)
                send.assert_called_once()
                self.assertIn('--force-failover', send.call_args.args)
                result = json.loads((folder / 'fault-command.json').read_text())
                self.assertFalse(result['acknowledged'])
                self.assertTrue(result['no_retry'])
                with self.assertRaises(FileExistsError):
                    runner.send_fault({'asg_name': 'synthetic'}, folder, 70)
                send.assert_called_once()

    def test_prior_fault_stops_run_before_any_target_or_login_work(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            prior = folder / 'load-tests/P4-RDS-FAILOVER-synthetic'
            prior.mkdir(parents=True)
            (prior / 'fault-intent.json').write_text('{}')
            with patch.object(runner.w1, 'LOCAL', folder), patch.object(runner, 'prepare') as prepare:
                with self.assertRaisesRegex(runner.lab.DataError, '^rds_fault_already_requested_use_verify_no_repeat$'):
                    runner.run()
                prepare.assert_not_called()

    def test_read_success_without_write_recovery_is_not_recovery(self):
        probes = [{'elapsed_seconds': 70 + i*5, 'at_utc': 'synthetic', 'read_ok': True, 'write_ok': False} for i in range(12)]
        self.assertIsNone(runner.recovery(probes, 60))

    def test_recovery_needs_ten_consecutive_post_fault_pairs(self):
        probes = [{'elapsed_seconds': 70+i*5, 'at_utc': str(i), 'read_ok': True, 'write_ok': True} for i in range(10)]
        self.assertIsNone(runner.recovery(probes[:9], 60))
        self.assertEqual(runner.recovery(probes, 60)['recovery_seconds'], 10)
        self.assertEqual(runner.recovery(probes, 60)['confirmation_seconds'], 55)
        probes[5]['write_ok'] = False
        self.assertIsNone(runner.recovery(probes, 60))

    def test_timeout_post_can_be_committed_without_post_retry(self):
        rows = [{'registrationId': 'a', 'schoolName': 'RDS-tag-000'}, {'registrationId': 'b', 'schoolName': 'RDS-tag-001'}]
        probes = [{'slot': 0, 'write_ok': True}, {'slot': 1, 'write_ok': False}]
        result = runner.audit(rows, probes, 'tag', 0, 2)
        self.assertTrue(all(result['checks'].values()))
        self.assertEqual(result['unconfirmed_http_but_committed'], 1)

    def test_duplicate_marker_missing_201_and_counter_mismatch_fail_audit(self):
        rows = [{'registrationId': 'a', 'schoolName': 'RDS-tag-000'}, {'registrationId': 'b', 'schoolName': 'RDS-tag-000'}]
        result = runner.audit(rows, [{'slot': 0, 'write_ok': True}, {'slot': 1, 'write_ok': True}], 'tag', 0, 3)
        self.assertFalse(result['checks']['no_duplicate_markers'])
        self.assertFalse(result['checks']['counter_matches_rows'])
        self.assertFalse(result['checks']['every_201_preserved'])

    def test_transport_failure_sends_one_request_and_emits_no_payload_or_cookie(self):
        client = Mock(base='http://127.0.0.1:1', csrf={'headerName': 'X-CSRF-TOKEN', 'token': 'synthetic-private'})
        client.opener.open.side_effect = urllib.error.URLError('synthetic-private')
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            status, body, _ = runner.request(client, 'POST', '/api/events/synthetic/registrations', {'schoolName': 'synthetic-private'})
        self.assertEqual(status, 0)
        self.assertIsNone(body)
        client.opener.open.assert_called_once()
        self.assertEqual(output.getvalue(), '')

    def test_invalid_or_cached_style_body_is_not_accepted_as_db_read_write(self):
        self.assertFalse(runner.read_valid(200, {'success': True, 'data': None}, 'event'))
        self.assertFalse(runner.read_valid(200, {'success': True, 'data': {'id': 'event'}}, 'event'))
        body = {'success': True, 'data': {'eventId': 'event', 'registeredCount': 2, 'capacity': 10, 'remaining': 8}}
        self.assertTrue(runner.read_valid(200, body, 'event'))
        self.assertFalse(runner.write_valid(200, {'success': True, 'data': {'eventId': 'event', 'status': 'CONFIRMED'}}, 'event'))

    def test_background_load_cancellation_terminates_its_own_process(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            stop = threading.Event(); stop.set()
            process = Mock(returncode=15)
            process.poll.return_value = None
            report = {'requests': 0, 'actual_rps': 0, 'unexpected_error_rate': 0, 'dropped_iterations': 0,
                      'apis': {}, 'thresholds_passed': False}
            def start(*args, **kwargs):
                (folder / 'load/result.json').write_text(json.dumps(report))
                return process
            with patch.object(runner.w1.subprocess, 'Popen', side_effect=start), contextlib.redirect_stdout(io.StringIO()):
                code = runner.w1.phase(folder, 'load', 600, argparse.Namespace(rps=20), {'base_url': 'http://127.0.0.1:1'},
                                       {'events': []}, stop_event=stop)
                self.assertEqual(code, 15)
                process.terminate.assert_called_once()

    def test_complete_api_audit_and_html_and_missing_failover_event(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            context = {'connection': {'asg_name': 'synthetic'}, 'dataset': {}, 'event_id': 'event', 'tag': 'tag',
                       'before_apps': {'instances': [{'id': 'a'}, {'id': 'b'}]},
                       'before_counters': {'event': {'capacity': 1000, 'registeredCount': 0, 'remaining': 1000}}}
            probes = [{'slot': i, 'elapsed_seconds': i*5 if i < 12 else 70+(i-12)*5,
                       'at_utc': '2026-01-01T00:00:00+00:00', 'read_ok': True, 'write_ok': True} for i in range(22)]
            rows = [{'registrationId': str(i), 'schoolName': f'RDS-tag-{i:03}'} for i in range(22)]
            files = {'context.json': context, 'fault-intent.json': {'elapsed_seconds': 60, 'requested_at_utc': '2026-01-01T00:01:00+00:00'},
                     'observation.json': {'errors': [], 'load_codes': [0]}, 'load/result.json': {'thresholds_passed': True}}
            for name, data in files.items():
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data))
            (folder / 'probes.jsonl').write_text('\n'.join(json.dumps(row) for row in probes))
            (folder / 'states.jsonl').write_text(json.dumps({'apps': context['before_apps']}))
            final = {'event': {'capacity': 1000, 'registeredCount': 22, 'remaining': 978}}
            with patch.object(runner, 'db_state', return_value={'status': 'available', 'multi_az': True}), \
                    patch.object(runner.s1, 'counters', return_value=final), patch.object(runner, 'applicants', return_value=rows), \
                    patch.object(runner.s1, 'aws', return_value={'Events': [{'Message': 'Multi-AZ instance failover completed'}]}) as events, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(runner.verify(folder, Mock()), 0)
                self.assertEqual(len(list(folder.glob('recovery-*.html'))), 1)
                events.return_value = {'Events': [{'Message': 'ordinary maintenance'}]}
                self.assertEqual(runner.verify(folder, Mock()), 1)
                results = [json.loads(path.read_text()) for path in sorted(folder.glob('verification-*.json'))]
                self.assertTrue(results[0]['all_checks_passed'])
                self.assertFalse(results[1]['checks']['failover_completed_event'])


if __name__ == '__main__':
    unittest.main()
