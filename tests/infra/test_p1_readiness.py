"""P1 readiness evidence with synthetic states; no AWS calls."""

import copy
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('p1_check', ROOT / 'scripts/load/check_p1.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class P1ReadinessTest(unittest.TestCase):
    def setUp(self):
        self.state = {'min': 2, 'max': 2, 'desired': 2, 'health_check_type': 'ELB',
                      'instances': [{'id': name, 'az': zone, 'lifecycle': 'InService', 'health': 'Healthy', 'launch_version': '2'}
                                    for name, zone in [('a', 'zone-a'), ('b', 'zone-b')]],
                      'targets': [{'id': name, 'state': 'healthy'} for name in ['a', 'b']]}
        self.counters = {'synthetic-event': {'capacity': 1000, 'registeredCount': 551, 'remaining': 449}}
        self.baseline = {'before_state': {'instances': [{'launch_version': '2'}]},
                         'before_counters': self.counters, 'version': 'synthetic'}
        self.probes = [{'ok': True, 'instance': 'a' if i % 2 else 'b', 'version': 'synthetic'} for i in range(40)]

    def evaluate(self, *, before=None, after=None, probes=None, counters=None):
        return runner.evaluate(before or self.state, after or self.state,
                               self.probes if probes is None else probes, self.baseline,
                               self.counters if counters is None else counters)

    def test_two_healthy_nodes_serving_same_app_pass(self):
        self.assertTrue(all(self.evaluate().values()))

    def test_same_az_or_unhealthy_target_does_not_pass(self):
        state = copy.deepcopy(self.state)
        state['instances'][1]['az'] = 'zone-a'
        self.assertFalse(self.evaluate(after=state)['two_availability_zones'])
        state['targets'][1]['state'] = 'initial'
        self.assertFalse(self.evaluate(after=state)['asg_and_alb_healthy'])

    def test_one_serving_node_or_failed_probe_is_not_hidden(self):
        probes = [{**row, 'instance': 'a'} for row in self.probes]
        self.assertFalse(self.evaluate(probes=probes)['both_registered_nodes_served_api'])
        probes[0]['ok'] = False
        self.assertFalse(self.evaluate(probes=probes)['all_40_api_probes_ok'])
        self.assertFalse(self.evaluate(probes=[])['all_40_api_probes_ok'])

    def test_changed_version_and_counter_require_review(self):
        probes = copy.deepcopy(self.probes)
        probes[0]['version'] = 'changed'
        self.assertFalse(self.evaluate(probes=probes)['same_application_version'])
        self.assertFalse(self.evaluate(counters={'synthetic-event': {}})['event_counters_preserved'])

    def test_p0_state_is_rejected_before_aws_target_queries(self):
        with patch.object(runner.lab, 'current_stack', return_value={}), \
                patch.object(runner.lab, 'execute', return_value='P0'), patch.object(runner.s1, 'snapshot') as snapshot:
            with self.assertRaisesRegex(runner.lab.DataError, '^p1_apply_required_before_check$'):
                runner.check()
            snapshot.assert_not_called()


if __name__ == '__main__':
    unittest.main()
