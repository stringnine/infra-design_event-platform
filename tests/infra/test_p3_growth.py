"""P3 observation verdicts and operator confirmation; no live AWS or node calls."""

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
SPEC = importlib.util.spec_from_file_location('p3_growth_test', ROOT / 'scripts/load/run_p3_growth.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def state(at, count):
    return {'at_utc': at, 'min': 2, 'max': 4, 'desired': count, 'health_check_type': 'ELB',
            'instances': [{'id': f'synthetic-private-{i}', 'lifecycle': 'InService', 'health': 'Healthy'} for i in range(count)],
            'targets': [{'id': f'synthetic-private-{i}', 'state': 'healthy'} for i in range(count)]}


class P3GrowthTest(unittest.TestCase):
    def setUp(self):
        self.end = '2026-01-01T00:18:00+00:00'
        self.rows = [state('2026-01-01T00:00:00+00:00', 2), state('2026-01-01T00:07:00+00:00', 4),
                     state('2026-01-01T00:30:00+00:00', 2), state('2026-01-01T00:30:35+00:00', 2)]

    def test_expand_and_return_with_two_post_core_samples_passes(self):
        self.assertTrue(all(runner.evaluate(self.rows, self.end).values()))

    def test_no_scale_out_is_not_reported_as_success(self):
        result = runner.evaluate([row for row in self.rows if row['desired'] == 2], self.end)
        self.assertFalse(result['scale_out_desired_observed'])
        self.assertFalse(result['additional_healthy_capacity_observed'])

    def test_desired_only_is_not_ready_capacity(self):
        rows = copy.deepcopy(self.rows)
        for item in rows[1]['targets'][2:]:
            item['state'] = 'initial'
        self.assertFalse(runner.evaluate(rows, self.end)['additional_healthy_capacity_observed'])

    def test_return_must_be_stable_after_core_and_fully_drained(self):
        self.assertFalse(runner.recovered(self.rows[:3], self.end))
        self.assertFalse(runner.recovered([state('2026-01-01T00:15:00+00:00', 2), self.rows[-1]], self.end))
        row = copy.deepcopy(self.rows[-1])
        row['instances'].append({'id': 'synthetic-old', 'lifecycle': 'Terminating', 'health': 'Healthy'})
        self.assertFalse(runner.restored(row))

    def test_unhealthy_capacity_and_wrong_bounds_are_not_hidden(self):
        rows = copy.deepcopy(self.rows)
        rows[1]['targets'][0]['state'] = 'unhealthy'
        rows[1]['targets'][1]['state'] = 'unhealthy'
        rows[1]['targets'][2]['state'] = 'unhealthy'
        self.assertFalse(runner.evaluate(rows, self.end)['at_least_two_healthy_observed'])
        rows[1]['max'] = 5
        self.assertFalse(runner.evaluate(rows, self.end)['capacity_bounds_kept'])

    def test_wrong_policy_metric_label_target_or_disabled_scale_in_rejected(self):
        target = 'arn:synthetic:targetgroup/example/id'
        policy = {'PolicyType': 'TargetTrackingScaling', 'TargetTrackingConfiguration': {
            'TargetValue': 3000, 'DisableScaleIn': False, 'PredefinedMetricSpecification': {
                'PredefinedMetricType': 'ALBRequestCountPerTarget', 'ResourceLabel': 'app/example/id/targetgroup/example/id'}}}
        self.assertTrue(runner.policy_valid(policy, target))
        for change in ({'TargetValue': 300}, {'DisableScaleIn': True},
                       {'PredefinedMetricSpecification': {'PredefinedMetricType': 'ASGAverageCPUUtilization'}}):
            wrong = copy.deepcopy(policy)
            wrong['TargetTrackingConfiguration'].update(change)
            self.assertFalse(runner.policy_valid(wrong, target))

    def test_missing_confirmation_does_not_prepare_or_start_load(self):
        with patch.object(runner.sys, 'argv', ['run_p3_growth.py']), patch.object(runner, 'run') as start, \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                runner.main()
            start.assert_not_called()

    def test_non_p3_state_rejected_before_asg_reads(self):
        with patch.object(runner.lab, 'current_stack', return_value={}), \
                patch.object(runner.lab, 'execute', return_value=json.dumps({'profile': {'value': 'P2'}, 'provision_only': {'value': False}})), \
                patch.object(runner.s1, 'aws') as query:
            with self.assertRaisesRegex(runner.lab.DataError, '^p3_app_mode_required$'):
                runner.prepare()
            query.assert_not_called()

    def test_capacity_html_is_generated_without_node_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            runner.export_capacity(folder, self.rows)
            text = (folder / 'scaling.html').read_text(encoding='utf-8')
            self.assertIn('<svg', text)
            self.assertIn('ALB + ASG healthy', text)
            self.assertNotIn('synthetic-private', text)

    def test_failed_p2_reference_stops_before_asg_queries(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'load-tests/P2-GROWTH-synthetic').mkdir(parents=True)
            def read(path):
                return {'all_checks_passed': False} if path.name == 'verification.json' else {}
            with patch.object(runner.w1, 'LOCAL', folder), patch.object(runner.lab, 'current_stack', return_value={}), \
                    patch.object(runner.lab, 'execute', return_value=json.dumps({'profile': {'value': 'P3'}, 'provision_only': {'value': False}})), \
                    patch.object(runner.lab, 'read_json', side_effect=read), patch.object(runner.s1, 'aws') as query:
                with self.assertRaisesRegex(runner.lab.DataError, '^p2_growth_baseline_not_passed$'):
                    runner.prepare()
                query.assert_not_called()

    def test_runner_aws_calls_are_read_only_and_have_no_ssm(self):
        source = (ROOT / 'scripts/load/run_p3_growth.py').read_text(encoding='utf-8')
        calls = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute) and node.func.attr == 'aws']
        self.assertTrue(calls)
        for call in calls:
            self.assertIn(call.args[1].value, ('autoscaling', 'elbv2'))
            self.assertTrue(call.args[2].value.startswith('describe-'))


if __name__ == '__main__':
    unittest.main()
