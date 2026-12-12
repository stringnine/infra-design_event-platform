"""Growth curve and explicit operator confirmation; no live AWS or HTTP."""

import contextlib
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('growth_runner', ROOT / 'scripts/load/run_growth.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class GrowthRunnerTest(unittest.TestCase):
    def test_reviewed_curve_is_tenfold_with_recovery(self):
        self.assertEqual([stage['target_rps'] for stage in runner.STAGES], [20, 200, 200, 20, 20])
        self.assertEqual(sum(stage['seconds'] for stage in runner.STAGES), 1080)
        self.assertEqual(runner.expected_requests(runner.STAGES), 151200)

    def test_unconfirmed_or_wrong_profile_never_starts_preflight(self):
        for argv in (['run_growth.py'], ['run_growth.py', '--profile', 'P3', '--confirm-load']):
            with self.subTest(argv=argv), patch.object(runner.sys, 'argv', argv), \
                    patch.object(runner, 'run') as execute, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    runner.main()
                execute.assert_not_called()

    def test_fixed_node_verification_rejects_scaling_or_unhealthy_targets(self):
        state = {'min': 2, 'max': 2, 'desired': 2, 'health_check_type': 'ELB',
                 'instances': [{'id': value, 'lifecycle': 'InService', 'health': 'Healthy'} for value in ('a', 'b')],
                 'targets': [{'id': value, 'state': 'healthy'} for value in ('a', 'b')]}
        self.assertTrue(runner.s1.healthy(state, 2))
        self.assertFalse(runner.s1.healthy({**state, 'desired': 3}, 2))
        self.assertFalse(runner.s1.healthy({**state, 'targets': state['targets'][:1]}, 2))


if __name__ == '__main__':
    unittest.main()
