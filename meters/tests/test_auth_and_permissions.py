import time
from unittest import mock

from django.contrib.auth.models import AnonymousUser, User
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.core.cache import cache
from django.http import HttpResponse
from django.test import RequestFactory, override_settings
from django.urls import resolve

from meters import permission_middleware
from meters.permissions import ACCESS_CHECKED_AT_KEY
from meters.views import auth as auth_views

from .helpers import LOCMEM_CACHE, NoDbTestCase

HOST = {'HTTP_HOST': 'localhost'}


def access(permissions):
    return {
        'person_id': 'P1', 'display_name': 'Tester', 'groups': [{'id': 'g', 'name': 'G'}],
        'has_cms_access': True, 'menus': [], 'menu_ids': [], 'permissions': permissions,
    }


@override_settings(
    CACHES=LOCMEM_CACHE,
    AUTHENTICATION_BACKENDS=['django.contrib.auth.backends.ModelBackend'],
)
class LoginThrottleTests(NoDbTestCase):
    def setUp(self):
        cache.clear()
        self.rf = RequestFactory()
        # signals เขียน login_failed ลง SQL Server -- ห้ามแตะ DB จริงใน test
        p1 = mock.patch('meters.signals.activity.log_activity_safe')
        p2 = mock.patch('django.contrib.auth.backends.ModelBackend.authenticate', return_value=None)
        p3 = mock.patch('meters.views.auth.check_challenge', return_value=(True, True))   # ตอบถูกเสมอ -- ดู test_captcha.py
        for patcher in (p1, p2, p3):
            patcher.start()
            self.addCleanup(patcher.stop)

    def post_login(self, username='bob', ip='10.0.0.1'):
        req = self.rf.post('/login/', {'username': username, 'password': 'x'},
                           REMOTE_ADDR=ip, **HOST)
        req.user = AnonymousUser()
        req.session = SessionStore()
        return auth_views.login_view(req)

    def test_blocks_after_repeated_failures_per_user(self):
        codes = [self.post_login().status_code for _ in range(7)]
        self.assertEqual(codes[:5], [200] * 5)
        self.assertEqual(codes[5:], [429, 429])

    def test_blocked_request_does_not_try_ldap(self):
        for _ in range(5):
            self.post_login()
        with mock.patch('meters.views.auth.AuthenticationForm.is_valid') as is_valid:
            self.assertEqual(self.post_login().status_code, 429)
        is_valid.assert_not_called()

    def test_other_user_from_same_ip_not_blocked_by_user_limit(self):
        for _ in range(5):
            self.post_login('bob')
        self.assertEqual(self.post_login('alice').status_code, 200)


class LoginCsrfFailureTests(NoDbTestCase):
    """ส่งฟอร์มล็อกอินซ้ำหลังครั้งแรกผ่าน (token เปลี่ยนแล้ว) ต้องไม่เจอหน้า 403 ดิบ"""

    def fail(self, path, user, permissions=None):
        req = RequestFactory().post(path, {'username': 'u', 'password': 'p'}, **HOST)
        req.user, req.session = user, SessionStore()
        req.session['cms_permissions'] = permissions or {}
        with mock.patch('django.contrib.auth.authenticate') as auth, self.settings(DEBUG=False):
            resp = auth_views.csrf_failure(req, 'CSRF token incorrect.')
        auth.assert_not_called()
        return resp

    def test_already_logged_in_goes_home(self):
        resp = self.fail('/login/', User(username='u'), {'dashboard_view': True})
        self.assertEqual(resp.status_code, 302)
        self.assertNotIn('login', resp.url)

    def test_not_logged_in_gets_fresh_form(self):
        resp = self.fail('/login/', AnonymousUser())
        self.assertEqual(resp.status_code, 403)
        self.assertIn('หมดอายุแล้ว', resp.content.decode())
        self.assertIn('csrfmiddlewaretoken', resp.content.decode())

    def test_other_pages_still_forbidden(self):
        resp = self.fail('/upload/', User(username='u'))
        self.assertEqual(resp.status_code, 403)
        self.assertNotIn('loginForm', resp.content.decode())


class LoginStoresDeptCodeTests(NoDbTestCase):
    """หน่วยงานต้องลง session ตั้งแต่ล็อกอิน ไม่ใช่รอรอบดึงสิทธิ์ 10 นาที (เมนูประกาศ/กรองมิเตอร์ตามหน่วยงานใช้ค่านี้)"""

    @override_settings(CACHES=LOCMEM_CACHE)
    def test_successful_login_keeps_dept_code(self):
        user = User(username='kas')
        user.cms_groups = [{'id': 'g', 'name': 'G'}]
        user.cms_permissions = {'meter_management': True}
        user.cms_dept_code = '5029'
        req = RequestFactory().post('/login/', {'username': 'kas', 'password': 'x'}, **HOST)
        req.user = AnonymousUser()
        req.session = SessionStore()
        with mock.patch('meters.views.auth.AuthenticationForm.is_valid', return_value=True), \
                mock.patch('meters.views.auth.AuthenticationForm.get_user', return_value=user), \
                mock.patch('meters.views.auth.looks_automated', return_value=False), \
                mock.patch('meters.views.auth.login'):
            auth_views.login_view(req)
        self.assertEqual(req.session['cms_dept_code'], '5029')


class SafeNextUrlTests(NoDbTestCase):
    def make(self, next_url, permissions):
        req = RequestFactory().post('/login/', {'next': next_url}, **HOST)
        req.session = {'cms_permissions': permissions}
        return auth_views._safe_next_url(req)

    def test_keeps_query_string(self):
        self.assertEqual(self.make('/download/?month=5', {'excel_download': True}),
                         '/download/?month=5')

    def test_rejects_url_without_permission(self):
        self.assertEqual(self.make('/download/', {'meter_management': True}), '/meters/')

    def test_rejects_other_host(self):
        self.assertEqual(self.make('https://evil.example/meters/', {'meter_management': True}),
                         '/meters/')


@override_settings(CMS_ACCESS_REFRESH_SECONDS=600)
class PermissionMiddlewareTests(NoDbTestCase):
    def setUp(self):
        self.mw = permission_middleware.CMSMenuPermissionMiddleware(lambda r: HttpResponse())

    def request(self, path, permissions, checked_at=None):
        req = RequestFactory().get(path, **HOST)
        req.user = User(username='bob')
        req.session = SessionStore()
        req.session['cms_permissions'] = permissions
        req.session[ACCESS_CHECKED_AT_KEY] = int(time.time()) if checked_at is None else checked_at
        req.resolver_match = resolve(path)
        return req

    def test_allowed_menu_passes(self):
        req = self.request('/meters/', {'meter_management': True})
        self.assertIsNone(self.mw.process_view(req, None, (), {}))

    def test_session_keepalive_open_to_any_user_with_a_menu(self):
        req = self.request('/session/keepalive/', {'meter_management': True})
        self.assertIsNone(self.mw.process_view(req, None, (), {}))

    def test_menu_without_permission_is_404(self):
        req = self.request('/dashboard/', {'meter_management': True})
        self.assertEqual(self.mw.process_view(req, None, (), {}).status_code, 404)

    def test_no_permission_at_all_redirects(self):
        req = self.request('/dashboard/', {})
        resp = self.mw.process_view(req, None, (), {})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, '/no-permission/')

    def test_stale_permissions_are_refreshed_from_k2(self):
        req = self.request('/dashboard/', {'meter_management': True}, checked_at=1)
        with mock.patch.object(permission_middleware, 'fetch_user_access',
                               return_value=access({'dashboard_group': True, 'dashboard_view': True})):
            self.assertIsNone(self.mw.process_view(req, None, (), {}))
        self.assertEqual(req.session['cms_permissions'], {'dashboard_group': True, 'dashboard_view': True})

    def test_revoked_user_is_logged_out(self):
        req = self.request('/meters/', {'meter_management': True}, checked_at=1)
        revoked = access({})
        revoked['groups'] = []
        with mock.patch.object(permission_middleware, 'fetch_user_access', return_value=revoked), \
                mock.patch.object(permission_middleware, 'logout') as logout:
            resp = self.mw.process_view(req, None, (), {})
        logout.assert_called_once()
        self.assertEqual(resp.url, '/login/')

    def test_db_error_keeps_existing_permissions(self):
        req = self.request('/meters/', {'meter_management': True}, checked_at=1)
        with mock.patch.object(permission_middleware, 'fetch_user_access',
                               side_effect=RuntimeError('db down')):
            self.assertIsNone(self.mw.process_view(req, None, (), {}))
        self.assertGreater(req.session[ACCESS_CHECKED_AT_KEY], 1)

    def test_fresh_session_does_not_query_k2(self):
        req = self.request('/meters/', {'meter_management': True})
        with mock.patch.object(permission_middleware, 'fetch_user_access') as fetch:
            self.mw.process_view(req, None, (), {})
        fetch.assert_not_called()


class SessionKeepaliveTests(NoDbTestCase):
    """ปุ่ม "ใช้งานต่อ" ในคำเตือนก่อนหมดเวลา -- POST อย่างเดียว ตอบ 204 ให้ session_timer.js"""

    def test_post_returns_no_content(self):
        req = RequestFactory().post('/session/keepalive/', **HOST)
        req.user = User(username='bob')
        self.assertEqual(auth_views.session_keepalive(req).status_code, 204)

    def test_get_not_allowed(self):
        req = RequestFactory().get('/session/keepalive/', **HOST)
        req.user = User(username='bob')
        self.assertEqual(auth_views.session_keepalive(req).status_code, 405)

    def test_session_renews_on_every_request(self):
        from django.conf import settings
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
