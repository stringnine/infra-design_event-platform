"""S1 target, fault-once and recovery evidence guards; no live AWS calls."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('s1_runner', ROOT / 'scripts/load/run_s1.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def state(at='2026-01-01T00:00:20+00:00', node='new', target_state='healthy'):
    return {'at_utc': at, 'min': 1, 'max': 1, 'desired': 1, 'health_check_type': 'ELB',
            'instances': [{'id': node, 'lifecycle': 'InService', 'health': 'Healthy'}],
            'targets': [{'id': node, 'state': target_state}]}


class S1Test(unittest.TestCase):
    def test_fault_and_recovery_need_explicit_flags(self):
        for command in ('run', 'recover'):
            with self.subTest(command=command), patch.object(runner.sys, 'argv', ['run_s1.py', command]), \
                    patch.object(runner, 'run_fault') as fault, patch.object(runner, 'status_or_recover') as recover, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    runner.main()
                fault.assert_not_called()
                recover.assert_not_called()

    def test_healthy_requires_fixed_capacity_and_alb_health(self):
        self.assertTrue(runner.healthy(state(), 1))
        for modified in ({'min': 0}, {'max': 2}, {'health_check_type': 'EC2'},
                         {'targets': [{'id': 'new', 'state': 'initial'}]}, {'instances': []}):
            self.assertFalse(runner.healthy({**state(), **modified}, 1))

    def test_started_run_cannot_send_another_fault(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / 'started.json').write_text('{}')
            with patch.object(runner, 'latest', return_value=path), patch.object(runner, 'send') as send:
                with self.assertRaisesRegex(runner.lab.DataError, '^s1_already_started_use_status_no_repeat_fault$'):
                    runner.run_fault()
                send.assert_not_called()

    def test_fixed_fault_does_not_stop_frontend_or_database(self):
        script = runner.remote_script('stop')
        self.assertIn('stop --timeout 5 backend', script)
        self.assertNotIn(' down', script)
        self.assertNotIn('stop frontend', script)
        self.assertNotIn('terminate-instances', script)
        with self.assertRaises(runner.lab.DataError):
            runner.remote_script('anything')

    def test_send_command_targets_one_prepared_instance(self):
        with patch.object(runner, 'aws', return_value={'Command': {'CommandId': 'synthetic'}}) as aws:
            self.assertEqual(runner.send({'connection': {}, 'target': 'one'}, 'stop'), 'synthetic')
            args = aws.call_args.args
            self.assertEqual(args[args.index('--instance-ids') + 1], 'one')
            parameters = json.loads(args[args.index('--parameters') + 1])
            self.assertEqual(len(parameters['commands']), 1)

    def test_remote_output_keeps_only_fixed_timestamp_markers(self):
        response = {'Status': 'Success', 'ResponseCode': 0,
                    'StandardOutputContent': 'PRIVATE=hidden\nS1_REQUESTED=2026-01-01T00:00:00Z\nS1_FINISHED=2026-01-01T00:00:01Z\n',
                    'StandardErrorContent': 'hidden'}
        with patch.object(runner, 'aws', return_value=response):
            record = runner.command_state({'connection': {}, 'target': 'one'}, 'command')
        self.assertNotIn('hidden', json.dumps(record))
        self.assertEqual(set(record['markers']), {'REQUESTED', 'FINISHED'})

    def test_recovery_needs_ten_successes_and_new_node_serving(self):
        fault = '2026-01-01T00:00:00+00:00'
        probes = [{'at_utc': f'2026-01-01T00:00:{i:02}+00:00', 'ok': i >= 2, 'instance': 'new'} for i in range(12)]
        states = [state('2026-01-01T00:00:01+00:00', 'old', 'unhealthy'), state()]
        result = runner.derive(probes, states, fault, 'old', 1)
        self.assertEqual(result['t_service_utc'], probes[2]['at_utc'])
        self.assertEqual(result['t_stable_utc'], probes[11]['at_utc'])
        self.assertEqual(result['probe_failures'], 2)
        self.assertIsNotNone(result['t_detect_observed_utc'])
        self.assertIsNotNone(result['t_capacity_observed_utc'])
        self.assertIsNone(runner.derive(probes[:-1], states, fault, 'old', 1)['t_stable_utc'])
        unseen = [{**row, 'instance': 'old'} for row in probes]
        self.assertIsNone(runner.derive(unseen, states, fault, 'old', 1)['t_capacity_observed_utc'])

    def test_missed_unhealthy_poll_is_not_fabricated(self):
        result = runner.derive([], [state(node='old', target_state='draining')],
                               '2026-01-01T00:00:00+00:00', 'old', 1)
        self.assertIsNone(result['t_detect_observed_utc'])
        self.assertIsNotNone(result['t_target_not_healthy_observed_utc'])

    def test_recovery_cannot_start_backend_on_replacement_node(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / 'context.json').write_text(json.dumps({'connection': {}, 'target': 'old', 'target_group': 'tg', 'count': 1}))
            with patch.object(runner, 'latest', return_value=path), patch.object(runner.lab, 'current_stack', return_value={}), \
                    patch.object(runner, 'snapshot', return_value=state()), patch.object(runner, 'send') as send, \
                    contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(runner.lab.DataError, '^original_node_no_longer_in_service_do_not_restart_another_node$'):
                    runner.status_or_recover(True)
                send.assert_not_called()


if __name__ == '__main__':
    unittest.main()
