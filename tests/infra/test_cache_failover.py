"""Cache promotion, continuity and single fault guards using synthetic inputs only."""

import contextlib
import ast
import copy
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('cache_fault_test', ROOT / 'scripts/load/run_cache_failover.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class CacheFailoverTest(unittest.TestCase):
    def test_real_fault_needs_explicit_flag(self):
        with patch.object(runner.sys, 'argv', ['run_cache_failover.py', 'run']), patch.object(runner, 'run') as run, \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                runner.main()
            run.assert_not_called()

    def test_available_different_az_primary_replica_are_required(self):
        state = {'status': 'available', 'multi_az': 'enabled', 'failover': 'enabled', 'pending': {},
                 'members': [{'role': 'primary', 'az': 'a'}, {'role': 'replica', 'az': 'b'}]}
        self.assertTrue(runner.ready(state))
        wrong = copy.deepcopy(state); wrong['members'][1]['az'] = 'a'
        self.assertFalse(runner.ready(wrong))
        self.assertFalse(runner.ready({**state, 'status': 'modifying'}))

    def pairs(self, count=20):
        return [{'elapsed_seconds': 60+i, 'completed_elapsed_seconds': 60+i+.1,
                 'completed_at_utc': 'synthetic', 'cache_ok': True, 'db_ok': True} for i in range(count)]

    def test_no_sampled_outage_is_continuity_and_not_zero_second_recovery(self):
        result = runner.evaluate_pairs(self.pairs(), 60)
        self.assertTrue(result['stable_after_fault'])
        self.assertFalse(result['interruption_observed'])
        self.assertIsNone(result['recovery_seconds'])

    def test_last_interruption_resets_stability_and_requires_db_read_too(self):
        rows = self.pairs()
        rows[2]['cache_ok'] = False
        self.assertAlmostEqual(runner.evaluate_pairs(rows, 60)['recovery_seconds'], 3.1)
        rows[-2]['db_ok'] = False
        self.assertFalse(runner.evaluate_pairs(rows, 60)['stable_after_fault'])

    def test_uncertain_test_failover_is_one_shot(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            context = {'connection': {'asg_name': 'synthetic'}, 'before_cache': {'group_id': '0001'}}
            with patch.object(runner.s1, 'aws', side_effect=RuntimeError('synthetic')) as send, contextlib.redirect_stdout(io.StringIO()):
                runner.send_fault(context, folder, 60)
                self.assertIn('test-failover', send.call_args.args)
                self.assertTrue(json.loads((folder / 'fault-command.json').read_text())['no_retry'])
                with self.assertRaises(FileExistsError):
                    runner.send_fault(context, folder, 61)
                send.assert_called_once()

    def test_prior_attempt_stops_before_aws_preflight(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            prior = folder / 'load-tests/P4-CACHE-FAILOVER-synthetic'
            prior.mkdir(parents=True); (prior / 'fault-intent.json').write_text('{}')
            with patch.object(runner.w1, 'LOCAL', folder), patch.object(runner, 'prepare') as prepare:
                with self.assertRaisesRegex(runner.lab.DataError, '^cache_fault_already_requested_use_verify_no_repeat$'):
                    runner.run()
                prepare.assert_not_called()

    def test_hits_must_be_from_new_primary_after_promotion(self):
        context = {'connection': {}, 'before_cache': {'primary': 'old'}}
        states = [{'cache': {'primary': 'new', 'at_utc': '2026-01-01T00:02:20+00:00'}}]
        with patch.object(runner.s1, 'aws', return_value={'Datapoints': [{'Sum': 7}]}) as aws:
            result = runner.cache_hits(context, {'primary': 'new'}, states, '2026-01-01T00:10:00+00:00')
            self.assertEqual(result['sum'], 7)
            self.assertEqual(result['start_at_utc'], '2026-01-01T00:03:00+00:00')
            self.assertIn('Name=CacheClusterId,Value=new', aws.call_args.args)
            aws.reset_mock()
            result = runner.cache_hits(context, {'primary': 'old'}, states, '2026-01-01T00:10:00+00:00')
            self.assertEqual(result['points'], 0)
            aws.assert_not_called()

    def test_read_probes_have_no_business_post(self):
        source = (ROOT / 'scripts/load/run_cache_failover.py').read_text(encoding='utf-8')
        calls = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute) and node.func.attr == 'request']
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(call.args[1].value == 'GET' for call in calls))

    def test_verification_exports_html_and_requires_resumed_cache_use(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            before = {'primary': 'old', 'endpoint': 'synthetic'}
            after = {'primary': 'new', 'endpoint': 'synthetic', 'status': 'available', 'multi_az': 'enabled',
                     'failover': 'enabled', 'pending': {}, 'members': [{'role': 'primary', 'az': 'a'}, {'role': 'replica', 'az': 'b'}]}
            apps = {'instances': [{'id': 'a'}, {'id': 'b'}]}
            context = {'connection': {'asg_name': 'synthetic'}, 'dataset': {}, 'before_cache': before, 'before_apps': apps,
                       'before_counters': {'event': {'registeredCount': 117}}, 'rds_reference_overall_passed': False}
            probes = [{'elapsed_seconds': i, 'completed_elapsed_seconds': i+.1, 'completed_at_utc': 'synthetic',
                       'cache_ok': True, 'db_ok': True} for i in range(90)]
            for name, value in {'fault-intent.json': {'elapsed_seconds': 60, 'requested_at_utc': '2026-01-01T00:01:00+00:00'},
                                'observation.json': {'errors': [], 'load_codes': [0], 'ended_at_utc': '2026-01-01T00:10:00+00:00'},
                                'load/result.json': {'thresholds_passed': True}}.items():
                path = folder / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value))
            (folder / 'probes.jsonl').write_text('\n'.join(json.dumps(row) for row in probes))
            (folder / 'states.jsonl').write_text(json.dumps({'cache': after, 'apps': apps}))
            with patch.object(runner.lab, 'current_stack', return_value=context['connection']), patch.object(runner, 'cache_state', return_value=after), \
                    patch.object(runner.s1, 'aws', return_value={'Events': [{'Message': 'Failover from primary to replica completed'}]}), \
                    patch.object(runner, 'cache_hits', return_value={'points': 1, 'sum': 7}) as metrics, \
                    patch.object(runner.s1, 'counters', return_value=context['before_counters']), \
                    patch.object(runner.rds, 'db_state', return_value={'status': 'available', 'multi_az': True}), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(runner.verify(folder, context), 0)
                self.assertTrue(list(folder.glob('recovery-*.html')))
                self.assertFalse(context['rds_reference_overall_passed'])
                metrics.return_value = {'points': 0, 'sum': 0}
                self.assertEqual(runner.verify(folder, context), 1)
                results = [json.loads(path.read_text()) for path in sorted(folder.glob('verification-*.json'))]
                self.assertTrue(results[0]['all_checks_passed'])
                self.assertFalse(results[1]['checks']['new_primary_cache_use_observed'])


if __name__ == '__main__':
    unittest.main()
