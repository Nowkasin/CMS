from datetime import date
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase

from meters.services import space_profile as service
from meters.views.system_settings import system_settings


class SpaceReopenWindowTests(SimpleTestCase):
    def test_previous_calendar_month_handles_year_boundary_leap_year_and_empty(self):
        for latest, expected in (
            (date(2026, 12, 31), date(2026, 11, 30)),
            (date(2027, 1, 31), date(2026, 12, 31)),
            (date(2028, 3, 31), date(2028, 2, 29)),
            (None, None),
        ):
            self.assertEqual(service.reopenable_space_period(latest), expected)

    def test_backend_allows_previous_month_and_rejects_older_latest_or_missing_round(self):
        latest = date(2026, 12, 31)
        for target in (date(2026, 11, 30), date(2026, 10, 31), latest):
            conn = MagicMock()
            cursor = conn.cursor.return_value
            cursor.fetchone.return_value = (latest,)
            with patch.object(service, 'get_db_connection', return_value=conn), \
                 patch.object(service, '_lock') as lock, \
                 patch.object(service, '_period_status', return_value='CLOSED'), \
                 patch.object(service, '_snapshot_rows', return_value=[{'SubArea_id': 'A1'}]) as snapshot:
                if target.month == 11:
                    service.reopen_space_period(target, 'correct data', 'admin')
                    conn.commit.assert_called_once()
                    self.assertIn('UPDATE dbo.Contract_Location_Period', cursor.execute.call_args.args[0])
                else:
                    with self.assertRaisesMessage(service.SpaceProfileError, 'เฉพาะเดือนก่อนรอบล่าสุด'):
                        service.reopen_space_period(target, 'correct data', 'admin')
                    conn.commit.assert_not_called()
                    conn.rollback.assert_called_once()
                    snapshot.assert_not_called()
                    self.assertFalse(any('UPDATE' in c.args[0] for c in cursor.execute.call_args_list))
            lock.assert_called_once_with(cursor)
            self.assertIn('UPDLOCK, HOLDLOCK', cursor.execute.call_args_list[0].args[0])
            conn.close.assert_called_once()

    def test_empty_periods_and_database_error_fail_without_writes(self):
        for latest in (None, RuntimeError('database unavailable')):
            conn = MagicMock()
            if isinstance(latest, Exception):
                conn.cursor.return_value.execute.side_effect = latest
            else:
                conn.cursor.return_value.fetchone.return_value = (None,)
            with patch.object(service, 'get_db_connection', return_value=conn), \
                 patch.object(service, '_lock'), patch.object(service, '_period_status', return_value='CLOSED'):
                with self.assertRaises((service.SpaceProfileError, RuntimeError)):
                    service.reopen_space_period(date(2026, 10, 31), 'reason', 'admin')
            conn.commit.assert_not_called()
            conn.rollback.assert_called_once()
            conn.close.assert_called_once()

    def request(self, payload=None):
        factory = RequestFactory()
        request = factory.post('/', payload) if payload else factory.get('/')
        request.user = MagicMock(username='admin')
        request.session = {}
        return request

    def periods(self):
        return [{'Period_date': date(2026, month, day), 'Period_status': status} for month, day, status in (
            (12, 31, 'OPEN'), (11, 30, 'CLOSED'), (10, 31, 'CLOSED'))]

    def test_settings_renders_reopen_form_only_for_november(self):
        with patch('meters.views.system_settings.is_cms_admin', return_value=True), \
             patch('meters.views.system_settings.list_space_periods', return_value=self.periods()):
            response = system_settings(self.request())
        self.assertContains(response, 'data-confirm-yes="ยืนยันเปิดรอบ"', count=1)
        self.assertContains(response, 'data-confirm-title="เปิดรอบ พฤศจิกายน 2569 ให้แก้ไข"')
        self.assertNotContains(response, 'data-confirm-title="เปิดรอบ ตุลาคม 2569 ให้แก้ไข"')
        self.assertContains(response, '<button type="button" disabled')

    def test_tampered_post_is_rejected_by_real_service_without_update_or_activity_result(self):
        request = self.request({'action': 'reopen', 'period': '2026-10-31', 'reason': 'attempt'})
        conn = MagicMock()
        conn.cursor.return_value.fetchone.return_value = (date(2026, 12, 31),)
        with patch('meters.views.system_settings.is_cms_admin', return_value=True), \
             patch('meters.views.system_settings.list_space_periods', return_value=self.periods()), \
             patch.object(service, 'get_db_connection', return_value=conn), \
             patch.object(service, '_lock'), patch.object(service, '_period_status', return_value='CLOSED'):
            response = system_settings(request)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'เปิดย้อนหลังได้เฉพาะเดือนก่อนรอบล่าสุดของระบบ 1 เดือนเท่านั้น')
        self.assertFalse(hasattr(request, 'activity_result'))
        conn.commit.assert_not_called()
        self.assertFalse(any('UPDATE' in c.args[0] for c in conn.cursor.return_value.execute.call_args_list))
