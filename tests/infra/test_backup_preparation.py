"""PITR marker timing and no-repeat guards without AWS or application access."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('backup_prepare_test', ROOT / 'scripts/recovery/prepare_backup.py')
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class BackupPreparationTest(unittest.TestCase):
    def test_mark_needs_explicit_write_permission(self):
        with patch.object(runner.sys, 'argv', ['prepare_backup.py', 'mark']), patch.object(runner, 'mark') as mark, \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                runner.main()
            mark.assert_not_called()

    def test_backup_must_cover_confirmation_plus_clock_margin(self):
        self.assertFalse(runner.covers_marker('2026-01-01T00:00:29Z', '2026-01-01T00:00:00+00:00'))
        self.assertTrue(runner.covers_marker('2026-01-01T00:00:30Z', '2026-01-01T00:00:00+00:00'))
        self.assertFalse(runner.covers_marker('2025-12-31T23:59:59Z', '2026-01-01T00:00:00Z'))

    def test_existing_intent_runs_status_instead_of_another_post(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory); (folder / 'marker-intent.json').write_text('{}')
            with patch.object(runner, 'WORK', folder), patch.object(runner, 'status', return_value=2) as status, \
                    patch.object(runner.lab, 'current_stack') as target:
                self.assertEqual(runner.mark(), 2)
                status.assert_called_once()
                target.assert_not_called()

    def test_reconciliation_is_get_only_and_records_confirmed_business_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            client = Mock()
            client.request.return_value = (200, {'success': True, 'data': {'totalElements': 1, 'items': [{
                'id': 'marker', 'eventId': 'event', 'schoolName': 'PITR-tag-before', 'status': 'CONFIRMED',
                'registeredAt': '2026-01-01T00:00:00Z'}]}})
            with patch.object(runner, 'WORK', Path(directory)):
                result = runner.reconcile({'event_id': 'event', 'tag': 'tag'}, (client, 'user'))
                self.assertEqual(result['registration_id'], 'marker')
                self.assertEqual(client.request.call_args.args[0], 'GET')
                text = (Path(directory) / 'marker-before.json').read_text()
                self.assertNotIn('schoolName', text)
                self.assertNotIn('password', text)

    def test_missing_marker_is_not_silently_reposted(self):
        client = Mock()
        client.request.return_value = (200, {'success': True, 'data': {'totalElements': 0, 'items': []}})
        with self.assertRaisesRegex(runner.lab.DataError, '^backup_marker_unconfirmed_do_not_repeat_post$'):
            runner.reconcile({'event_id': 'event', 'tag': 'tag'}, (client, 'user'))
        client.request.assert_called_once()


if __name__ == '__main__':
    unittest.main()
