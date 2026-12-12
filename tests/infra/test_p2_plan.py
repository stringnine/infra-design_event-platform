"""P2 secret handling and plan-only guards; no AWS or Terraform execution."""

import importlib.util
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('p2_plan', ROOT / 'scripts/infra/plan_p2.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class P2PlanTest(unittest.TestCase):
    def prepare_p3(self, folder, *, passed=True, profile='P3'):
        for name in ('lab.tfvars', 'lab.deployment.tfvars'):
            (folder / name).write_text('')
        (folder / 'lab.app-mode.tfvars').write_text('provision_only = false\n')
        override = f'profile = "{profile}"\nscaling_metric = "alb"\nrequests_per_target_per_minute = 3000\n'
        if profile == 'P4':
            override += 'apply_immediately = true\n'
        (folder / ('lab.' + profile.lower() + '.tfvars')).write_text(override)
        baseline = folder / ('load-tests/P3-GROWTH-synthetic' if profile == 'P4' else 'load-tests/P2-GROWTH-synthetic')
        (baseline / 'growth').mkdir(parents=True)
        (baseline / 'growth/result.json').write_text(json.dumps({'thresholds_passed': passed}))
        (baseline / 'growth/execution.json').write_text(json.dumps({'k6_exit_code': 0 if passed else 99}))
        (baseline / 'verification.json').write_text(json.dumps({'all_checks_passed': passed}))

    def test_p3_failed_growth_stops_before_secret_read(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            self.prepare_p3(folder, passed=False)
            with patch.object(runner, 'LOCAL', folder), patch.object(runner.lab, 'current_stack', return_value={}), \
                    patch.object(runner.lab, 'execute', return_value='P2'), patch.object(runner, 'cache_token') as read:
                with self.assertRaisesRegex(runner.lab.DataError, '^comparison_baseline_not_passed$'):
                    runner.plan('lab-p3', 'P3')
                read.assert_not_called()

    def test_p4_requires_successful_p3_growth_before_service_or_secret_reads(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            self.prepare_p3(folder, passed=False, profile='P4')
            with patch.object(runner, 'LOCAL', folder), patch.object(runner.lab, 'current_stack', return_value={}), \
                    patch.object(runner.lab, 'execute', return_value='P3'), patch.object(runner.lab, 'aws') as aws, \
                    patch.object(runner, 'cache_token') as read:
                with self.assertRaisesRegex(runner.lab.DataError, '^comparison_baseline_not_passed$'):
                    runner.plan('lab-p4', 'P4')
                aws.assert_not_called()
                read.assert_not_called()

    def test_p4_immediate_flag_is_explicit_and_other_overrides_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            self.prepare_p3(folder, profile='P4')
            path = folder / 'lab.p4.tfvars'
            path.write_text(path.read_text().replace('true', 'false'))
            with patch.object(runner, 'LOCAL', folder), patch.object(runner.lab, 'current_stack') as read:
                with self.assertRaisesRegex(runner.lab.DataError, '^p4_reviewed_override_required$'):
                    runner.plan('lab-p4', 'P4')
                read.assert_not_called()

    def test_p4_pending_changes_are_rejected_before_immediate_plan(self):
        db = {'DBInstanceStatus': 'available', 'PendingModifiedValues': {'DBInstanceClass': 'synthetic-other'}}
        cache = {'Status': 'available', 'PendingModifiedValues': {}}
        with patch.object(runner.lab, 'aws', side_effect=[{'DBInstances': [db]}, {'ReplicationGroups': [cache]}]):
            with self.assertRaisesRegex(runner.lab.DataError, '^p4_existing_pending_changes_review_required$'):
                runner.check_p4_pending_changes({'region': 'synthetic', 'asg_name': 'synthetic'})

    def test_p4_plan_preserves_p3_policy_and_does_not_apply(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            self.prepare_p3(folder, profile='P4')
            process = Mock(stdout=iter([b'synthetic plan output\n']), returncode=0)
            with patch.object(runner, 'LOCAL', folder), patch.object(runner.lab, 'current_stack', return_value={}), \
                    patch.object(runner.lab, 'execute', return_value='P3'), patch.object(runner, 'check_p4_pending_changes') as pending, \
                    patch.object(runner, 'cache_token', return_value=('synthetic-valid-token-1234', 'synthetic-version')), \
                    patch.object(runner.subprocess, 'Popen', return_value=process) as start, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(runner.plan('lab-p4', 'P4'), 0)
                args = start.call_args.args[0]
                self.assertIn('plan', args)
                self.assertNotIn('apply', args)
                self.assertIn('-var-file=../../../../.local/lab.p4.tfvars', args)
                self.assertNotIn('-var-file=../../../../.local/lab.p3.tfvars', args)
                pending.assert_called_once()

    def test_p4_access_update_uses_current_p4_without_website_or_old_baseline_reads(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            self.prepare_p3(folder, profile='P4')
            process = Mock(stdout=iter([b'synthetic access plan\n']), returncode=0)
            with patch.object(runner, 'LOCAL', folder), patch.object(runner.lab, 'current_stack', return_value={}), \
                    patch.object(runner.lab, 'execute', return_value='P4'), patch.object(runner, 'check_p4_pending_changes'), \
                    patch.object(runner, 'cache_token', return_value=('synthetic-valid-token-1234', 'synthetic-version')), \
                    patch.object(runner.lab, 'read_json', side_effect=AssertionError('baseline read unexpected')), \
                    patch.object(runner.lab, 'Client', side_effect=AssertionError('website access unexpected')), \
                    patch.object(runner.subprocess, 'Popen', return_value=process) as start, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(runner.plan('lab-p4-access', 'P4', access_update=True), 0)
                self.assertIn('plan', start.call_args.args[0])
                self.assertNotIn('apply', start.call_args.args[0])
                record = json.loads((folder / 'lab-p4-access-preparation.json').read_text())
                self.assertTrue(record['access_update'])
                self.assertEqual(record['previous_profile'], 'P4')

    def test_access_update_rejects_non_p4_before_reading_inputs(self):
        with patch.object(runner.lab, 'current_stack') as read:
            with self.assertRaisesRegex(runner.lab.DataError, '^access_update_requires_current_p4$'):
                runner.plan('lab-p3-access', 'P3', access_update=True)
            read.assert_not_called()

    def test_access_update_rejects_wrong_current_profile_before_secret_read(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            self.prepare_p3(folder, profile='P4')
            with patch.object(runner, 'LOCAL', folder), patch.object(runner.lab, 'current_stack', return_value={}), \
                    patch.object(runner.lab, 'execute', return_value='P3'), patch.object(runner, 'cache_token') as read:
                with self.assertRaisesRegex(runner.lab.DataError, '^current_p4_profile_required$'):
                    runner.plan('lab-p4-access', 'P4', access_update=True)
                read.assert_not_called()

    def test_p3_cpu_or_wrong_target_override_stops_before_aws(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            self.prepare_p3(folder)
            (folder / 'lab.p3.tfvars').write_text('profile = "P3"\nscaling_metric = "cpu"\n')
            with patch.object(runner, 'LOCAL', folder), patch.object(runner.lab, 'current_stack') as read:
                with self.assertRaisesRegex(runner.lab.DataError, '^p3_reviewed_override_required$'):
                    runner.plan('lab-p3', 'P3')
                read.assert_not_called()

    def test_p3_uses_plan_only_and_private_token_with_p3_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            self.prepare_p3(folder)
            process = Mock(stdout=iter([b'synthetic plan output\n']), returncode=0)
            with patch.object(runner, 'LOCAL', folder), patch.object(runner.lab, 'current_stack', return_value={}), \
                    patch.object(runner.lab, 'execute', return_value='P2'), \
                    patch.object(runner, 'cache_token', return_value=('synthetic-valid-token-1234', 'synthetic-version')), \
                    patch.object(runner.subprocess, 'Popen', return_value=process) as start, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(runner.plan('lab-p3', 'P3'), 0)
                args = start.call_args.args[0]
                self.assertIn('plan', args)
                self.assertNotIn('apply', args)
                self.assertIn('-var-file=../../../../.local/lab.p3.tfvars', args)
                self.assertNotIn('-var-file=../../../../.local/lab.p2.tfvars', args)
                self.assertNotIn('synthetic-valid-token-1234', ' '.join(args))
                self.assertEqual(start.call_args.kwargs['env']['TF_VAR_cache_auth_token'], 'synthetic-valid-token-1234')

    def test_token_is_validated_without_disclosing_invalid_value(self):
        with patch.object(runner.lab, 'aws', return_value={'SecretString': json.dumps({'REDIS_PASSWORD': 'synthetic_invalid_token'})}):
            with self.assertRaisesRegex(runner.lab.DataError, '^existing_cache_token_format_incompatible_stop_before_plan$'):
                runner.cache_token({'region': 'synthetic', 'app_secret_arn': 'synthetic'})

    def test_token_is_only_in_child_environment_and_debug_options_are_removed(self):
        with patch.dict(runner.os.environ, {'TF_LOG': 'TRACE', 'TF_LOG_PROVIDER': 'TRACE',
                                          'TF_CLI_ARGS_plan': '-destroy', 'TF_DATA_DIR': 'synthetic', 'AWS_PROFILE': 'synthetic'}):
            env = runner.child_environment('synthetic-valid-token-1234')
            self.assertEqual(env['TF_VAR_cache_auth_token'], 'synthetic-valid-token-1234')
            self.assertFalse(any(key.startswith(('TF_LOG', 'TF_CLI_ARGS')) for key in env))
            self.assertNotIn('TF_DATA_DIR', env)
            self.assertEqual(env['AWS_PROFILE'], 'synthetic')
            self.assertNotEqual(runner.os.environ.get('TF_VAR_cache_auth_token'), 'synthetic-valid-token-1234')

    def test_existing_output_and_path_traversal_stop_before_secret_read(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'lab-p2.tfplan').write_text('synthetic')
            with patch.object(runner, 'LOCAL', folder), patch.object(runner, 'cache_token') as read:
                for name in ['lab-p2', '../lab-p2', 'other']:
                    with self.subTest(name=name), self.assertRaises(runner.lab.DataError):
                        runner.plan(name)
                read.assert_not_called()

    def test_var_file_cannot_override_private_environment_token(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'lab.tfvars').write_text('cache_auth_token = null\n')
            with patch.object(runner, 'LOCAL', folder), patch.object(runner, 'cache_token') as read:
                with self.assertRaisesRegex(runner.lab.DataError, '^cache_token_must_not_be_in_input_files$'):
                    runner.plan('lab-p2')
                read.assert_not_called()


if __name__ == '__main__':
    unittest.main()
