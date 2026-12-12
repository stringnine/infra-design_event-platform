"""Read-only baseline preparation and invalid-input handling without AWS traffic."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('load_runner', ROOT / 'scripts/load/run_w1.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class LoadRunnerTest(unittest.TestCase):
    def test_invalid_or_missing_confirmation_never_starts_preflight(self):
        for argv in (['run_w1.py'], ['run_w1.py', '--confirm-load', '--rps', '1000']):
            with self.subTest(argv=argv), patch.object(runner.sys, 'argv', argv), \
                    patch.object(runner, 'preflight') as prepare, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    runner.main()
                prepare.assert_not_called()

    def test_shortened_warmup_is_rejected_before_aws_access(self):
        with patch.object(runner.sys, 'argv', ['run_w1.py', '--confirm-load', '--warmup-seconds', '10']), \
                patch.object(runner, 'preflight') as prepare, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(runner.main(), 1)
            prepare.assert_not_called()

    def test_duplicate_event_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / 'load-data'
            folder.mkdir()
            result = {'users':3000,'admins':1,'events':[{'id':'synthetic-duplicate'}]*20,
                      'tls_verify_full':True,'sample_user_login':True}
            (folder / 'result-synthetic.json').write_text(json.dumps(result), encoding='utf-8')
            with patch.object(runner, 'LOCAL', Path(directory)):
                with self.assertRaisesRegex(runner.lab.DataError, '^dataset_result_invalid$'):
                    runner.dataset()

    def test_extra_events_stop_before_any_load(self):
        connection = {'region':'ap-northeast-2','asg_name':'synthetic-asg','base_url':'http://synthetic-alb.example'}
        outputs = {'profile':{'value':'P0'},'provision_only':{'value':False}}
        group = {'MinSize':1,'MaxSize':1,'DesiredCapacity':1,'HealthCheckType':'ELB',
                 'Instances':[{'LifecycleState':'InService','HealthStatus':'Healthy'}]}
        result = {'dataset':'loadtest','events':[]}
        with patch.object(runner.lab, 'current_stack', return_value=connection), \
                patch.object(runner.lab, 'execute', return_value=json.dumps(outputs)), \
                patch.object(runner.lab, 'aws', return_value={'AutoScalingGroups':[group]}), \
                patch.object(runner, 'dataset', return_value=(Path('synthetic.json'),result)), \
                patch.object(runner.lab, 'read_json', return_value={'connection':connection,'prefix':'loadtest'}), \
                patch.object(runner.lab.Client, 'request', return_value=(200,{'success':True,'data':{'totalElements':21}})):
            with self.assertRaisesRegex(runner.lab.DataError, '^w1_requires_frozen_twenty_events$'):
                runner.preflight()

    def test_multi_node_asg_is_rejected_for_p0(self):
        connection={'region':'ap-northeast-2','asg_name':'synthetic-asg'}
        group={'MinSize':2,'MaxSize':2,'DesiredCapacity':2,'HealthCheckType':'ELB','Instances':[]}
        with patch.object(runner.lab, 'current_stack', return_value=connection), \
                patch.object(runner.lab, 'execute', return_value=json.dumps({'profile':{'value':'P0'},'provision_only':{'value':False}})), \
                patch.object(runner.lab, 'aws', return_value={'AutoScalingGroups':[group]}), \
                patch.object(runner, 'dataset') as data:
            with self.assertRaisesRegex(runner.lab.DataError, '^p0_healthy_fixed_single_node_required$'):
                runner.preflight()
            data.assert_not_called()

    def test_p1_requires_two_healthy_alb_targets(self):
        connection = {'region': 'ap-northeast-2', 'asg_name': 'synthetic-asg'}
        group = {'MinSize': 2, 'MaxSize': 2, 'DesiredCapacity': 2, 'HealthCheckType': 'ELB',
                 'TargetGroupARNs': ['synthetic-target-group'],
                 'Instances': [{'InstanceId': name, 'LifecycleState': 'InService', 'HealthStatus': 'Healthy'} for name in ('a', 'b')]}
        responses = [{'AutoScalingGroups': [group]}, {'TargetHealthDescriptions': [
            {'Target': {'Id': 'a'}, 'TargetHealth': {'State': 'healthy'}},
            {'Target': {'Id': 'b'}, 'TargetHealth': {'State': 'initial'}}]}]
        with patch.object(runner.lab, 'current_stack', return_value=connection), \
                patch.object(runner.lab, 'execute', return_value=json.dumps({'profile': {'value': 'P1'}, 'provision_only': {'value': False}})), \
                patch.object(runner.lab, 'aws', side_effect=responses):
            with self.assertRaisesRegex(runner.lab.DataError, '^p1_all_targets_healthy_required$'):
                runner.stack_preflight('P1')

    def profile_fixture(self, folder, profile, changed=False, reference=True):
        connection = {'region': 'ap-northeast-2', 'asg_name': 'synthetic-asg', 'base_url': 'http://synthetic-alb.example'}
        events = [{'id': f'synthetic-{i}', 'capacity': 50 if i == 19 else 1000} for i in range(20)]
        state = {event['id']: {'capacity': event['capacity'], 'registeredCount': {17: 1, 18: 500, 19: 50}.get(i, 0),
                              'remaining': event['capacity'] - {17: 1, 18: 500, 19: 50}.get(i, 0)} for i, event in enumerate(events)}
        (folder / 'load-data').mkdir()
        (folder / 'load-data/settings.json').write_text(json.dumps({'connection': connection, 'prefix': 'synthetic'}))
        (folder / 'lab-release.json').write_text(json.dumps({'bundle_sha256': 'synthetic-bundle'}))
        if reference:
            path = folder / 'load-tests/P1-S1-synthetic'
            path.mkdir(parents=True)
            (path / 'context.json').write_text(json.dumps({'connection': connection, 'dataset': {'dataset': 'synthetic'},
                                                          'before_counters': state, 'app_bundle_sha256': 'synthetic-bundle'}))

        def request(method, path, data=None):
            self.assertEqual(method, 'GET')
            if path.startswith('/api/events?'):
                return 200, {'success': True, 'data': {'totalElements': 20}}
            event_id = path.split('/')[-2]
            item = dict(state[event_id])
            if changed and event_id == 'synthetic-0':
                item['registeredCount'] = 1
                item['remaining'] -= 1
            return 200, {'success': True, 'data': {**item, 'eventId': event_id, 'status': 'FULL' if item['remaining'] == 0 else 'OPEN'}}
        return connection, {'dataset': 'synthetic', 'events': events}, state, request

    def test_p1_preserves_551_registrations_and_full_event(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            connection, result, expected, request = self.profile_fixture(folder, 'P1')
            state = {}
            with patch.object(runner, 'LOCAL', folder), patch.object(runner, 'stack_preflight', return_value=(connection, {})), \
                    patch.object(runner, 'dataset', return_value=(Path('synthetic.json'), result)), \
                    patch.object(runner.lab.Client, 'request', side_effect=request):
                runner.preflight('P1', initial_state=state)
            self.assertEqual(state, expected)
            self.assertEqual(sum(item['registeredCount'] for item in state.values()), 551)

    def test_p1_changed_counter_and_missing_reference_stop_load(self):
        for changed, reference in [(True, True), (False, False)]:
            with self.subTest(changed=changed, reference=reference), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory)
                connection, result, _, request = self.profile_fixture(folder, 'P1', changed, reference)
                with patch.object(runner, 'LOCAL', folder), patch.object(runner, 'stack_preflight', return_value=(connection, {})), \
                        patch.object(runner, 'dataset', return_value=(Path('synthetic.json'), result)), \
                        patch.object(runner.lab.Client, 'request', side_effect=request):
                    with self.assertRaises(runner.lab.DataError):
                        runner.preflight('P1')

    def test_p0_still_rejects_nonzero_registrations(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            connection, result, _, request = self.profile_fixture(folder, 'P0')
            with patch.object(runner, 'LOCAL', folder), patch.object(runner, 'stack_preflight', return_value=(connection, {})), \
                    patch.object(runner, 'dataset', return_value=(Path('synthetic.json'), result)), \
                    patch.object(runner.lab.Client, 'request', side_effect=request):
                with self.assertRaisesRegex(runner.lab.DataError, '^w1_initial_event_state_changed$'):
                    runner.preflight()


if __name__ == '__main__':
    unittest.main()
