"""Recovery plan boundaries using synthetic state and mocked clients only."""

import base64
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('recovery_plan_test', ROOT / 'scripts/recovery/plan_recovery.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class RecoveryPlanTest(unittest.TestCase):
    def backend(self):
        return 'bucket="synthetic-state"\nkey="lab/state"\nregion="ap-northeast-2"\nencrypt=true\nkms_key_id="synthetic-kms"\nuse_lockfile=true\n'

    def test_backend_is_separate_and_preserves_encryption_and_lock(self):
        result = runner.backend_config(self.backend(), 'a' * 10)
        self.assertIn('key = "recovery/aaaaaaaaaa/terraform.tfstate"', result)
        self.assertIn('encrypt = true', result)
        self.assertIn('use_lockfile = true', result)
        self.assertIn('kms_key_id = "synthetic-kms"', result)

    def test_backend_rejects_credentials_and_unlocked_state(self):
        for raw in (self.backend() + 'access_key="not-a-credential"\n',
                    self.backend().replace('use_lockfile=true', 'use_lockfile=false')):
            with self.assertRaises(runner.lab.DataError):
                runner.backend_config(raw, 'a' * 10)

    def test_backend_rejects_source_state_key_reuse(self):
        with self.assertRaisesRegex(runner.lab.DataError, 'must_differ'):
            runner.backend_config(self.backend().replace('lab/state', 'recovery/aaaaaaaaaa/terraform.tfstate'), 'a' * 10)

    def test_nested_state_extracts_only_required_blueprint(self):
        config = {'db_host': 'db.invalid', 'app_secret_arn': 'synthetic-secret-arn', 'log_groups': {'app': 'app', 'bootstrap': 'boot'}}
        script = "cat > /etc/event-platform/runtime.json <<'RUNTIME'\n" + json.dumps(config) + "\nRUNTIME\naws s3 cp 's3://synthetic/releases/bundle.tar.gz' file\necho '" + 'a' * 64 + "  /opt/event-platform/bundle.tar.gz'"
        values = {
            'module.database.aws_db_instance.this': {'identifier': 'synthetic', 'address': 'db.invalid', 'vpc_security_group_ids': ['db-sg'], 'db_subnet_group_name': 'db-subnet', 'parameter_group_name': 'db-params', 'instance_class': 'db.t4g.micro', 'engine_version': '17.12', 'allocated_storage': 20, 'kms_key_id': 'synthetic-kms', 'password': 'must-not-propagate'},
            'module.compute.aws_lb.this': {'dns_name': 'alb.invalid', 'arn': 'alb-arn', 'security_groups': ['alb-sg']},
            'module.compute.aws_autoscaling_group.this': {'vpc_zone_identifier': ['subnet-b', 'subnet-a']},
            'module.compute.aws_launch_template.this': {'user_data': base64.b64encode(script.encode()).decode(), 'image_id': 'synthetic-ami', 'instance_type': 't3.small', 'iam_instance_profile': [{'name': 'profile'}]},
            'module.security.aws_security_group.app': {'id': 'app-sg', 'vpc_id': 'vpc'},
            'module.security.aws_vpc_security_group_ingress_rule.http["operator"]': {'cidr_ipv4': '192.0.2.1/32', 'security_group_id': 'alb-sg', 'from_port': 80}}
        state = {'values': {'root_module': {'child_modules': [{'resources': [{'address': k, 'values': v} for k, v in values.items()]}]}}}
        context = {'connection': {'asg_name': 'synthetic', 'db_host': 'db.invalid', 'base_url': 'http://alb.invalid', 'app_secret_arn': 'synthetic-secret-arn', 'account': '000000000000'}, 'app_bundle_sha256': 'a' * 64}
        result = runner.source_blueprint(state, context)
        self.assertEqual(result['app_subnet_id'], 'subnet-a')
        self.assertEqual(result['allowed_cidrs'], ['192.0.2.1/32'])
        self.assertNotIn('must-not-propagate', json.dumps(result))
        values['module.security.aws_vpc_security_group_ingress_rule.http["operator"]']['cidr_ipv4'] = '0.0.0.0/0'
        with self.assertRaisesRegex(runner.lab.DataError, 'allowlist'):
            runner.source_blueprint(state, context)

    def test_existing_marker_intent_reconciles_without_another_post(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'marker-plan-intent.json').write_text('{}')
            client = Mock()
            client.request.return_value = (200, {'success': True, 'data': {'totalElements': 1, 'items': [{'id': 'marker', 'eventId': 'event', 'schoolName': 'PITR-tag-plan', 'status': 'CONFIRMED', 'registeredAt': '2026-01-01T00:00:00Z'}]}})
            with patch.object(runner, 'WORK', folder), patch.object(runner, 'login_user', return_value=(client, 'user')):
                result = runner.marker({'event_id': 'event', 'tag': 'tag'}, 2001, 'plan')
            self.assertEqual(result['registration_id'], 'marker')
            client.request.assert_called_once()
            self.assertEqual(client.request.call_args.args[0], 'GET')

    def test_missing_marker_is_never_reposted_after_uncertain_post(self):
        with tempfile.TemporaryDirectory() as directory:
            client = Mock()
            client.request.side_effect = [TimeoutError(), (200, {'success': True, 'data': {'totalElements': 0, 'items': []}}), (200, {'success': True, 'data': {'totalElements': 0, 'items': []}})]
            with patch.object(runner, 'WORK', Path(directory)), patch.object(runner, 'login_user', return_value=(client, 'user')):
                for _ in range(2):
                    with self.assertRaises(runner.lab.DataError):
                        runner.marker({'event_id': 'event', 'tag': 'tag'}, 2001, 'plan')
            self.assertEqual([c.args[0] for c in client.request.call_args_list], ['POST', 'GET', 'GET'])

    def test_cli_requires_marker_write_flag(self):
        with patch.object(runner.sys, 'argv', ['plan_recovery.py']), patch.object(runner, 'plan') as plan, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                runner.main()
            plan.assert_not_called()

    def test_existing_preparation_stops_before_any_live_request(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'inputs-recovery.tfvars.json').write_text('{}')
            with patch.object(runner, 'WORK', folder), patch.object(runner.lab, 'current_stack') as live:
                with self.assertRaisesRegex(runner.lab.DataError, 'output_exists'):
                    runner.plan('recovery')
                live.assert_not_called()


if __name__ == '__main__':
    unittest.main()
