from datetime import date
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from meters.services import space_profile as service
from meters.services.space_dashboard import dashboard_reference_data


class SpaceHistoryViewTests(SimpleTestCase):
    day = date(2026, 10, 31)

    def test_closed_report_reads_view_and_work_keeps_raw_snapshot(self):
        for report in (False, True):
            conn = MagicMock()
            cursor = conn.cursor.return_value
            cursor.description = [('SubArea_id',)]
            cursor.fetchall.return_value = [('VISIBLE',)]
            # Snapshot ทั้งรอบ 2 แถว View คืนเฉพาะ VISIBLE อีกแถวจึงเป็นรายการยกเลิก
            snapshot = [{'SubArea_id': 'VISIBLE'}, {'SubArea_id': 'CANCELLED'}]
            with patch.object(service, 'get_db_connection', return_value=conn), \
                 patch.object(service, '_period_status', return_value='CLOSED'), \
                 patch.object(service, '_snapshot_rows', return_value=snapshot) as raw:
                result = service.load_space_period(self.day, report=report)
            self.assertTrue(result['closed'])
            self.assertFalse(result['editable'])
            if report:
                self.assertEqual(result['rows'], [{'SubArea_id': 'VISIBLE'}])
                self.assertEqual(result['cancelled_rows'], [{'SubArea_id': 'CANCELLED'}])
                self.assertEqual(result['cancelled_count'], 1)
                self.assertIn('FROM dbo.v_Contract_Location_forBI_history', cursor.execute.call_args.args[0])
                self.assertEqual(cursor.execute.call_args.args[1], self.day)
                raw.assert_called_once()
            else:
                self.assertEqual(result['rows'], snapshot)
                raw.assert_called_once()
            conn.close.assert_called_once()

    def test_all_cancelled_report_is_empty_but_missing_snapshot_is_error(self):
        for exists in (True, False):
            conn = MagicMock()
            cursor = conn.cursor.return_value
            cursor.description = [('SubArea_id',)]
            cursor.fetchall.return_value = []
            snapshot = [{'SubArea_id': f'C{i}'} for i in range(4)] if exists else []
            with patch.object(service, 'get_db_connection', return_value=conn), \
                 patch.object(service, '_period_status', return_value='CLOSED'), \
                 patch.object(service, '_snapshot_rows', return_value=snapshot):
                if exists:
                    result = service.load_space_period(self.day, report=True)
                    self.assertEqual(result['rows'], [])
                    self.assertEqual(result['cancelled_count'], 4)
                else:
                    with self.assertRaises(service.SpaceProfileError):
                        service.load_space_period(self.day, report=True)
            conn.close.assert_called_once()

    def test_reopened_report_rejects_before_reading_snapshot(self):
        conn = MagicMock()
        with patch.object(service, 'get_db_connection', return_value=conn), \
             patch.object(service, '_period_status', return_value='OPEN'), \
             patch.object(service, '_working_date', return_value=self.day), \
             patch.object(service, '_snapshot_rows') as raw:
            with self.assertRaises(service.SpaceProfileError):
                service.load_space_period(self.day, report=True)
        raw.assert_not_called()

    def test_report_database_error_propagates_and_closes_connection(self):
        conn = MagicMock()
        conn.cursor.return_value.execute.side_effect = RuntimeError('database unavailable')
        with patch.object(service, 'get_db_connection', return_value=conn), \
             patch.object(service, '_period_status', return_value='CLOSED'):
            with self.assertRaises(RuntimeError):
                service.load_space_period(self.day, report=True)
        conn.close.assert_called_once()

    def test_monthly_trend_preserves_closed_month_with_zero_report_rows(self):
        conn = MagicMock()
        cursor = conn.cursor.return_value
        cursor.fetchall.side_effect = [[], [], [(self.day, None, None, None, None, None, None)]]
        with patch('meters.services.space_dashboard.get_db_connection', return_value=conn):
            _, _, months = dashboard_reference_data(2026)
        self.assertEqual(months[(2026, 10)], [])
        sql, start, end = cursor.execute.call_args.args
        self.assertIn('LEFT JOIN dbo.v_Contract_Location_forBI_history', sql)
        self.assertEqual((start, end), (date(2026, 10, 1), date(2027, 10, 1)))
