import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from meters.services import space_snapshot_maintenance as maintenance
from meters.services.space_profile import DETAIL_FIELDS, SpaceProfileError


class SnapshotMaintenanceTests(SimpleTestCase):
    day = date(2026, 10, 31)

    def test_plan_trims_and_deduplicates_but_never_invents_missing_area(self):
        cursor = MagicMock()
        cursor.fetchone.return_value = ('OPEN',)
        cursor.fetchall.return_value = [('A1', *(['เดิม'] * 5)), ('OTHER', *(['เดิม'] * 5))]
        plan = maintenance.cancellation_plan(cursor, self.day, [' A1 ', 'A1', 'MISSING'])
        self.assertEqual(plan['requested_count'], 2)
        self.assertEqual(plan['duplicate_count'], 1)
        self.assertEqual(plan['missing'], ['MISSING'])
        self.assertEqual([row['SubArea_id'] for row in plan['rows']], ['A1'])
        self.assertEqual(cursor.execute.call_args.args[1:], (self.day,))

    def test_apply_backs_up_then_updates_only_date_and_explicit_area(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchone.return_value = (1,)
        original = {'SubArea_id': 'A1', **dict.fromkeys(DETAIL_FIELDS, 'เดิม')}
        plan = {'period': self.day.isoformat(), 'missing': [], 'rows': [original]}
        verified = {**plan, 'rows': [{'SubArea_id': 'A1', **dict.fromkeys(DETAIL_FIELDS, 'ยกเลิก')}]}
        with TemporaryDirectory() as folder, patch.object(maintenance, 'get_db_connection', return_value=conn), patch.object(maintenance, '_lock'), patch.object(maintenance, 'cancellation_plan', side_effect=[plan, verified]):
            backup = Path(folder) / 'backup.json'
            self.assertEqual(maintenance.cancel_snapshot_details(self.day, ['A1'], backup, [original]), 1)
            self.assertEqual(json.loads(backup.read_text(encoding='utf-8'))['rows'], [original])
        self.assertEqual(conn.cursor.return_value.execute.call_args.args[1:], (*(['ยกเลิก'] * 5), self.day, 'A1'))
        conn.commit.assert_called_once()
        conn.rollback.assert_not_called()

    def test_missing_or_changed_rows_never_update(self):
        original = {'SubArea_id': 'A1', **dict.fromkeys(DETAIL_FIELDS, 'เดิม')}
        for plan in ({'missing': ['A1'], 'rows': []}, {'missing': [], 'rows': []}):
            conn = MagicMock()
            with TemporaryDirectory() as folder, patch.object(maintenance, 'get_db_connection', return_value=conn), patch.object(maintenance, '_lock'), patch.object(maintenance, 'cancellation_plan', return_value=plan):
                with self.assertRaises(SpaceProfileError):
                    maintenance.cancel_snapshot_details(self.day, ['A1'], Path(folder) / 'backup.json', [original])
            conn.cursor.return_value.execute.assert_not_called()
            conn.commit.assert_not_called()
            conn.rollback.assert_called_once()

    def test_failed_update_rolls_back_and_preserves_backup(self):
        original = {'SubArea_id': 'A1', **dict.fromkeys(DETAIL_FIELDS, None)}
        plan = {'missing': [], 'rows': [original]}
        conn = MagicMock()
        conn.cursor.return_value.execute.side_effect = RuntimeError('database failed')
        with TemporaryDirectory() as folder, patch.object(maintenance, 'get_db_connection', return_value=conn), patch.object(maintenance, '_lock'), patch.object(maintenance, 'cancellation_plan', return_value=plan):
            backup = Path(folder) / 'backup.json'
            with self.assertRaises(RuntimeError):
                maintenance.cancel_snapshot_details(self.day, ['A1'], backup, [original])
            self.assertTrue(backup.exists())
        conn.commit.assert_not_called()
        conn.rollback.assert_called_once()
