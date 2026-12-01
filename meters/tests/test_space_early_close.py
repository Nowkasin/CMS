from datetime import date
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase, override_settings

from meters.forms import SpacePeriodActionForm
from meters.services import space_profile as service
from meters.views.system_settings import system_settings
from meters.views.space_profile import space_profile_preview
from meters.log_middleware import _space_period_build
from django.http import HttpResponseRedirect


@override_settings(CMS_ADMIN_GROUP_IDS=['ADMIN'])
class EarlyCloseTests(SimpleTestCase):
    def request(self, reason='ทดสอบรอบ', admin=True):
        request = RequestFactory().post('/settings/', {'action': 'close_early', 'period': '2026-11-30', 'reason': reason})
        request.user = MagicMock(is_authenticated=True)
        request.session = {'cms_permissions': {'system_settings': True, 'space_profile_view': True},
                           'cms_groups': [{'id': 'ADMIN'}] if admin else []}
        return request

    def test_only_admin_settings_can_request_early_close_with_reason(self):
        for request in (self.request(admin=False),):
            with patch('meters.views.system_settings.close_space_period_early') as close:
                self.assertEqual(system_settings(request).status_code, 404)
            close.assert_not_called()
        request = self.request()
        with patch('meters.views.system_settings.close_space_period_early') as close:
            response = system_settings(request)
        self.assertEqual(response.status_code, 302)
        close.assert_called_once_with(date(2026, 11, 30), 'ทดสอบรอบ', request.user.get_username())
        self.assertIn('ทดสอบรอบ', _space_period_build(request, {}, None, HttpResponseRedirect('/'))['detail'])
        self.assertFalse(SpacePeriodActionForm({'action': 'close_early', 'period': '2026-11-30', 'reason': ' '}).is_valid())
        self.assertEqual(space_profile_preview(self.request()).status_code, 404)

    def test_early_close_only_current_month_and_reason_required(self):
        with patch.object(service.timezone, 'localdate', return_value=date(2026, 11, 29)), patch.object(service, 'get_db_connection') as connect:
            for day, reason in ((date(2026, 12, 31), 'test'), (date(2026, 10, 31), 'test'), (date(2026, 11, 30), '')):
                with self.assertRaises(service.SpaceProfileError):
                    service.close_space_period_early(day, reason, 'admin')
            connect.assert_not_called()

    def test_early_close_creates_next_period_without_changing_existing_input(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchone.return_value = (0,)
        day = date(2026, 11, 30)
        with patch.object(service.timezone, 'localdate', return_value=date(2026, 11, 29)), patch.object(service, 'get_db_connection', return_value=conn), patch.object(service, '_period_status', return_value='OPEN'), patch.object(service, '_working_date', return_value=day), patch.object(service, '_snapshot_rows', return_value=[]), patch.object(service, '_live_rows', return_value=[{'SubArea_id': 'A1'}]):
            self.assertEqual(service.close_space_period_early(day, 'ทดสอบ', 'admin'), 1)
        queries = conn.cursor.return_value.execute.call_args_list
        self.assertTrue(any(date(2026, 12, 31) in call.args for call in queries))
        self.assertFalse(any('UPDATE dbo.Contract_Location_Input' in call.args[0] for call in queries))
        conn.commit.assert_called_once()

    def test_future_open_period_cannot_load_live_data_or_save_before_first(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchone.return_value = (0,)
        day = date(2026, 12, 31)
        with patch.object(service.timezone, 'localdate', return_value=date(2026, 11, 29)), patch.object(service, 'get_db_connection', return_value=conn), patch.object(service, '_period_status', return_value='OPEN'), patch.object(service, '_snapshot_rows', return_value=[]), patch.object(service, '_live_rows') as live:
            result = service.load_space_period(day)
            self.assertTrue(result['pending_start'])
            self.assertFalse(result['editable'])
            live.assert_not_called()
            with self.assertRaises(service.SpaceProfileError):
                service.save_space_details(day, 'A1', {}, 'editor')
        conn.commit.assert_not_called()

    def test_future_period_becomes_editable_on_first_without_manual_open(self):
        conn = MagicMock()
        day = date(2026, 12, 31)
        with patch.object(service.timezone, 'localdate', return_value=date(2026, 12, 1)), patch.object(service, 'get_db_connection', return_value=conn), patch.object(service, '_period_status', return_value='OPEN'), patch.object(service, '_snapshot_rows', return_value=[]), patch.object(service, '_working_date', return_value=day), patch.object(service, '_live_rows', return_value=[{'SubArea_id': 'A1'}]):
            self.assertTrue(service.load_space_period(day)['editable'])
