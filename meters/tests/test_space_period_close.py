from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from django.http import HttpResponse, HttpResponseRedirect
from django.test import RequestFactory, SimpleTestCase

from meters.log_middleware import _space_period_build
from meters.services.space_profile import SpaceProfileError
from meters.views.space_profile import space_profile_preview
from meters.permission_middleware import CMSMenuPermissionMiddleware
from meters.services.space_profile import close_space_period
from types import SimpleNamespace


class UserCloseSpacePeriodTests(SimpleTestCase):
    period = date(2026, 5, 31)

    def request(self, values=None, permission=True):
        request = RequestFactory().post('/', {
            'action': 'close', 'tab': 'work', 'month': 5, 'year': 2569,
            'period': self.period.isoformat(), **(values or {}),
        })
        request.user = MagicMock(username='editor')
        request.session = {'cms_permissions': {'space_profile_view': permission}}
        return request

    def test_editor_can_close_without_admin_and_is_sent_to_history(self):
        request = self.request()
        with patch('meters.views.space_profile.get_period_navigation', return_value=(self.period, [])), patch('meters.views.space_profile.close_space_period') as close:
            response = space_profile_preview(request)
        close.assert_called_once_with(self.period, request.user.get_username())
        self.assertEqual(response.status_code, 302)
        self.assertIn('tab=history', response.url)
        self.assertIn('period=2026-05-31', response.url)
        self.assertEqual(request.activity_result['period_action'], 'close')

    def test_missing_permission_reopen_history_and_detail_are_rejected(self):
        requests = [
            (self.request(permission=False), None),
            (self.request({'action': 'reopen'}), None),
            (self.request({'tab': 'history'}), None),
            (self.request(), 'A1'),
        ]
        with patch('meters.views.space_profile.close_space_period') as close:
            for request, subarea in requests:
                self.assertEqual(space_profile_preview(request, subarea).status_code, 404)
        close.assert_not_called()

    def test_wrong_period_or_invalid_date_cannot_close(self):
        for value in ('bad', '2026-04-30'):
            request = self.request({'period': value})
            with patch('meters.views.space_profile.get_period_navigation', return_value=(self.period, [])), patch('meters.views.space_profile.load_space_period', return_value={'rows': [], 'closed': False, 'editable': True}), patch('meters.views.space_profile.close_space_period') as close:
                response = space_profile_preview(request)
            self.assertEqual(response.status_code, 200)
            close.assert_not_called()
            self.assertFalse(hasattr(request, 'activity_result'))

    def test_service_failure_keeps_form_and_does_not_report_success(self):
        for error in (SpaceProfileError('รอบนี้ปิดแล้ว'), RuntimeError('private database error')):
            request = self.request()
            with patch('meters.views.space_profile.get_period_navigation', return_value=(self.period, [])), patch('meters.views.space_profile.load_space_period', return_value={'rows': [], 'closed': False, 'editable': True}), patch('meters.views.space_profile.close_space_period', side_effect=error):
                response = space_profile_preview(request)
            self.assertEqual(response.status_code, 200)
            self.assertFalse(hasattr(request, 'activity_result'))
            self.assertNotContains(response, 'private database error')

    def test_period_log_requires_confirmed_success(self):
        request = self.request()
        redirect = HttpResponseRedirect('/history/')
        self.assertIsNone(_space_period_build(request, {}, None, redirect))
        request.activity_result = {'space_period': '2026-05-31', 'period_action': 'close'}
        self.assertIn('ปิดรอบข้อมูลพื้นที่และร้านค้า', _space_period_build(request, {}, None, redirect)['detail'])
        self.assertIsNone(_space_period_build(request, {}, None, HttpResponse(status=500)))

    def test_future_period_is_rejected_before_connecting_to_database(self):
        with patch('meters.services.space_profile.get_db_connection') as connect:
            with self.assertRaises(SpaceProfileError):
                close_space_period(date.today() + timedelta(days=40), 'editor')
        connect.assert_not_called()

    def test_simulated_group_cannot_close_even_with_menu_permission(self):
        request = self.request()
        request.session['cms_view_as'] = {'id': 'G'}
        request.resolver_match = SimpleNamespace(url_name='space_profile_preview')
        middleware = CMSMenuPermissionMiddleware(lambda request: None)
        with patch.object(middleware, '_refresh_access', return_value=True):
            self.assertEqual(middleware.process_view(request, None, (), {}).status_code, 403)
