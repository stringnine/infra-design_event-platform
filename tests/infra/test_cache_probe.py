"""Read-only diagnostic boundaries and response validation; no live SSM."""

import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('cache_probe_test', ROOT / 'scripts/load/cache_probe.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class CacheProbeTest(unittest.TestCase):
    def test_remote_script_compiles_and_contains_no_restart_or_flush(self):
        compile(runner.REMOTE.replace('__CHECK_KEY__', 'True'), '<remote>', 'exec')
        self.assertNotIn('FLUSH', runner.REMOTE.upper())
        self.assertNotIn('restart', runner.REMOTE)
        self.assertIn("command('PING')", runner.REMOTE)

    def test_diagnostic_is_bounded_to_one_or_two_distinct_nodes(self):
        with patch.object(runner.s1, 'aws') as aws:
            for nodes in ([], ['a', 'a'], ['a', 'b', 'c']):
                with self.subTest(nodes=nodes), self.assertRaises(runner.lab.DataError):
                    runner.collect({}, nodes)
            aws.assert_not_called()

    def test_success_is_validated_and_credentials_are_not_in_ssm_parameters(self):
        value = {'ok': True, 'cache_enabled': True, 'tls_auth_ping': True, 'keyspace_hits': 20, 'keyspace_misses': 1}
        responses = [{'Command': {'CommandId': 'synthetic'}},
                     {'Status': 'Success', 'ResponseCode': 0, 'StandardOutputContent': json.dumps(value)}]
        with patch.object(runner.s1, 'aws', side_effect=responses) as aws:
            result = runner.collect({}, ['synthetic-node'])
        self.assertEqual(result['records']['synthetic-node'], value)
        arguments = aws.call_args_list[0].args
        self.assertIn('send-command', arguments)
        self.assertEqual(arguments[arguments.index('--instance-ids') + 1], 'synthetic-node')
        parameters = json.loads(arguments[arguments.index('--parameters') + 1])
        self.assertIn('/run/event-platform/backend.env', parameters['commands'][0])
        self.assertNotIn('--secret-id', parameters['commands'][0])

    def test_failed_remote_command_is_not_treated_as_healthy(self):
        with patch.object(runner.s1, 'aws', side_effect=[{'Command': {'CommandId': 'synthetic'}},
                                                       {'Status': 'Failed', 'ResponseCode': 1}]), \
                self.assertRaisesRegex(runner.lab.DataError, '^cache_runtime_diagnostic_failed$'):
            runner.collect({}, ['synthetic-node'])


if __name__ == '__main__':
    unittest.main()
