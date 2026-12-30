"""ยิงรัว / สแกนช้า / สลับ IP / รหัสผ่านหลุด / แถบเตือนผู้ดูแล"""
import datetime
from importlib import import_module
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings

from meters import context_processors, scan_guard, signals
from meters.services import activity_log

from . import REAL_FETCH_LOGIN_HISTORY, REAL_FETCH_SECURITY_ALERTS
from .helpers import NoDbTestCase, fake_connection

NOW = datetime.datetime(2026, 12, 29, 10, 0)


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'alerts'}})
class AlertCase(NoDbTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        scan_guard._flood_counts.clear()
        scan_guard._places.clear()
        for name, target in (('log', 'meters.services.activity_log.log_activity_safe'),
                             ('ldap', 'meters.auth_backend.BuasriLDAPBackend.authenticate'),
                             ('automated', 'meters.views.auth.looks_automated'),
                             ('describe', 'meters.scan_guard.describe_ip')):
            patcher = mock.patch(target, return_value=None)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    def request(self, path='/', ip='10.9.9.9', user=None):
        request = RequestFactory().get(path, REMOTE_ADDR=ip)
        request.user = SimpleNamespace(is_authenticated=bool(user), get_username=lambda: user)
        return request

    def logged(self, action):
        return [c for c in self.log.call_args_list if c.args[0] == action]


class FloodTests(AlertCase):
    def test_flood_is_refused_logged_once_and_others_keep_working(self):
        guard = scan_guard.ScanGuardMiddleware(lambda r: HttpResponse('ok'))
        with mock.patch.object(scan_guard, 'FLOOD_PAGES_PER_MINUTE', 5), \
                mock.patch.object(scan_guard.time, 'time', return_value=6000):
            codes = [guard(self.request(user='bad')).status_code for _ in range(8)]
            self.assertEqual(codes, [200] * 5 + [429] * 3)
            self.assertEqual(guard(self.request(user='good')).status_code, 200)
            self.assertEqual(guard(self.request('/static/a.css', user='bad')).status_code, 200)
            self.assertEqual({guard(self.request(ip='127.0.0.1')).status_code for _ in range(8)}, {200})
        with mock.patch.object(scan_guard.time, 'time', return_value=6060):   # นาทีถัดไปใช้ได้อีก
            self.assertEqual(guard(self.request(user='bad')).status_code, 200)
        self.assertEqual(len(self.logged('request_flood')), 1)


class SlowAndDistributedTests(AlertCase):
    def test_slow_scan_is_blocked_by_the_daily_total(self):
        request = self.request(user='slow')
        for i in range(scan_guard.SCAN_DAY_POINTS):
            self.assertFalse(scan_guard.is_blocked(request), i)
            cache.delete('cms-scan:user:slow')   # เว้นเกิน 15 นาทีทุกครั้ง
            scan_guard.count_missing_page(self.request(f'/x{i}', user='slow'))
        self.assertTrue(scan_guard.is_blocked(request))
        self.assertEqual(len(self.logged('scan_blocked')), 1)

    def fail_logins(self, count, ips):
        for i in range(count):
            self.client.post('/login/', {'username': f'user{i}', 'password': 'x'},
                             REMOTE_ADDR=f'10.1.1.{i % ips + 1}', headers={'host': 'localhost'})

    def test_guessing_from_many_ips_turns_on_captcha_for_everyone(self):
        self.fail_logins(scan_guard.SITE_ATTACK_POINTS, ips=8)
        self.assertTrue(scan_guard.under_attack())
        self.assertEqual(len(self.logged('attack_mode')), 1)
        page = self.client.get('/login/', REMOTE_ADDR='10.2.2.2', headers={'host': 'localhost'})
        self.assertContains(page, 'name="captcha"')
        self.ldap.reset_mock()
        self.client.post('/login/', {'username': 'new', 'password': 'x'},
                         REMOTE_ADDR='10.2.2.2', headers={'host': 'localhost'})
        self.ldap.assert_not_called()
        for i in range(5):   # เครื่องใหม่ถูกบล็อกที่ 5 หน้า ไม่ใช่ 20
            scan_guard.count_missing_page(self.request(f'/a{i}', ip='10.3.3.3'))
        self.assertTrue(scan_guard.is_blocked(self.request(ip='10.3.3.3')))

    def test_one_shared_ip_does_not_raise_the_level_for_everyone(self):
        for _ in range(60):
            scan_guard.count_site_attack(self.request())
        self.assertFalse(scan_guard.under_attack())


class DownloadLimitTests(AlertCase):
    def test_the_eleventh_file_is_refused_and_reported_once(self):
        views = [scan_guard.limit_downloads(lambda r: HttpResponse('file')) for _ in range(2)]
        with mock.patch.object(scan_guard.time, 'time', return_value=6000):
            codes = [views[i % 2](self.request(user='bad', ip='8.8.8.8')).status_code for i in range(13)]
            self.assertEqual(codes, [200] * 10 + [429] * 3)   # สอง view นับรวมกัน
            self.assertEqual(views[0](self.request(user='good')).status_code, 200)
        self.assertEqual(len(self.logged('download_blocked')), 1)
        detail = self.logged('download_blocked')[0].kwargs['detail']
        self.assertIn('เครือข่ายภายนอก', detail)
        self.assertTrue(detail.endswith('IP 8.8.8.8'))

    def test_normal_pace_is_never_stopped(self):
        view = scan_guard.limit_downloads(lambda r: HttpResponse('file'))
        for minute in range(30):
            with mock.patch.object(scan_guard.time, 'time', return_value=6000 + minute * 60):
                self.assertEqual(view(self.request(user='somchai')).status_code, 200)

    def test_both_file_views_are_limited_but_not_on_a_developer_machine(self):
        from meters.views.download import download_excel
        from meters.views.export import export_meters_excel
        for view in (download_excel, export_meters_excel):
            cache.set('cms-download:bad:block', 1)
            self.assertEqual(view(self.request(user='bad')).status_code, 429)
        view = scan_guard.limit_downloads(lambda r: HttpResponse('file'))
        local = self.request(user='bad', ip='127.0.0.1')
        self.assertEqual(view(local).status_code, 429)
        with override_settings(DEBUG=True):
            self.assertEqual(view(local).status_code, 200)


class TwoPlacesTests(AlertCase):
    def visit(self, *steps, user='somchai'):
        for ip, at in steps:
            with mock.patch.object(scan_guard.time, 'time', return_value=6000 + at):
                scan_guard.check_two_places(self.request(user=user, ip=ip))
        return self.logged('two_places')

    def test_going_back_and_forth_is_reported_once(self):
        steps = [('10.1.1.5', 0), ('10.1.1.6', 10), ('10.1.1.5', 20), ('10.1.1.6', 30), ('10.1.1.5', 40)]
        calls = self.visit(*steps)
        self.assertEqual(len(calls), 1)
        for ip in ('10.1.1.5', '10.1.1.6'):
            self.assertIn(f'IP {ip} (เครือข่ายภายใน', calls[0].kwargs['detail'])

    def test_inside_and_outside_together(self):
        detail = self.visit(('10.1.1.5', 0), ('8.8.8.8', 10), ('10.1.1.5', 20))[0].kwargs['detail']
        self.assertIn('เครือข่ายภายใน', detail)
        self.assertIn('เครือข่ายภายนอก', detail)

    def test_normal_changes_are_not_reported(self):
        self.visit(('10.1.1.5', 0), ('10.1.1.6', 10), ('10.1.1.6', 20))                      # ย้ายเครือข่ายครั้งเดียว
        self.visit(('10.1.1.5', 0), ('10.1.1.6', 200), ('10.1.1.5', 400), user='slow')       # กลับมาหลัง 5 นาที
        self.visit(('8.8.8.8', 0), ('8.8.8.9', 10), ('8.8.8.8', 20), user='mobile')          # เน็ตมือถือวงเดิม
        self.visit(('10.1.1.5', 0), ('2001:4860::1', 10), ('10.1.1.5', 20), user='dual')     # IPv4/IPv6 เครื่องเดียว
        self.visit(('10.1.1.5', 0), ('127.0.0.1', 10), ('10.1.1.5', 20), user='proxy')
        self.assertEqual(self.logged('two_places'), [])


class ClientTextTests(AlertCase):
    def test_network_side(self):
        for ip, text in (('10.1.1.5', 'เครือข่ายภายใน'), ('8.8.8.8', 'เครือข่ายภายนอก'),
                         ('127.0.0.1', 'ไม่ทราบเครือข่าย'), ('', 'ไม่ทราบเครือข่าย')):
            self.assertEqual(scan_guard.network_label(ip), text)

    def test_ip_is_last_and_the_program_name_cannot_fake_it(self):
        request = self.request(ip='10.1.1.5')
        request.META['HTTP_USER_AGENT'] = 'IP 9.9.9.9 ' + 'x' * 900
        signals._on_login_failed(None, {'username': 'u'}, request)
        detail = self.logged('login_failed')[0].kwargs['detail']
        self.assertTrue(detail.endswith(' · IP 10.1.1.5'))
        self.assertNotIn('IP 9.9.9.9', detail)
        self.assertLess(len(detail), activity_log.MAX_DETAIL_LEN)

    def test_download_history_keeps_the_source_and_only_admins_see_it(self):
        from meters import log_middleware
        request = self.request('/?q=' + 'a' * 900, ip='10.1.1.5', user='somchai')
        response = HttpResponse(headers={'Content-Disposition': 'attachment; filename="x"'})
        state = {'spec': log_middleware.REGISTRY['export_meters'], 'before': None, 'kwargs': {}}
        log_middleware.ActivityLogMiddleware._finish(request, response, state)
        detail = self.logged('export_meters')[0].kwargs['detail']
        self.assertTrue(detail.endswith(' · IP 10.1.1.5'))
        self.assertLess(len(detail), activity_log.MAX_DETAIL_LEN)
        view = import_module('meters.views.activity_log')
        self.assertNotIn('10.1.1.5', view._CLIENT_LINE.sub('', detail))
        self.assertIn('ส่งออกมิเตอร์เป็น Excel', view._CLIENT_LINE.sub('', detail))


class LoginPlaceTests(AlertCase):
    def check(self, ip, history):
        request = SimpleNamespace(META={'REMOTE_ADDR': ip}, session={})
        with mock.patch.object(activity_log, 'fetch_login_history', **history):
            signals._check_login_place(request, 'somchai')
        return request.session

    def test_only_a_network_never_used_before_is_reported(self):
        history = {'return_value': [('10.1.1.5', NOW), ('10.2.2.5', NOW)]}
        session = self.check('10.2.2.99', history)
        self.assertEqual(session['cms_previous_login'], '29/12 10:00 น. · 10.1.1.5')
        self.check('127.0.0.1', history)
        self.check('10.9.9.9', {'return_value': []})   # ล็อกอินครั้งแรก
        self.assertEqual(self.logged('login_unusual'), [])
        self.check('10.9.9.9', history)
        self.assertEqual(len(self.logged('login_unusual')), 1)

    def test_database_error_does_not_stop_the_login(self):
        with self.assertLogs('meters.signals', 'ERROR'):
            self.assertEqual(self.check('10.9.9.9', {'side_effect': RuntimeError}), {})

    def test_history_reads_the_ip_from_the_log_text(self):
        conn, cursor = fake_connection(lambda sql, params: [
            ('เข้าสู่ระบบ · IP 10.1.1.5', NOW), ('เข้าสู่ระบบ · เครือข่ายภายใน · โปรแกรม: x · IP 10.1.1.5', NOW)])
        with mock.patch.object(activity_log, 'get_db_connection', return_value=conn):
            self.assertEqual(REAL_FETCH_LOGIN_HISTORY('somchai'), [('10.1.1.5', NOW)] * 2)
        self.assertEqual(cursor.executed[0][1], ('login', 'somchai', -90))


class AlertBannerTests(AlertCase):
    ROW = {'id': 7, 'label': 'พบการสแกนระบบ', 'user': '(เครื่องสแกน)', 'detail': '<b>x</b>', 'at': NOW}

    def alerts(self, **session):
        request = RequestFactory().get('/')
        request.user, request.session = User(username='boss'), session
        with mock.patch.object(context_processors, 'is_cms_admin', return_value=session.get('admin', False)), \
                mock.patch.object(activity_log, 'fetch_security_alerts', return_value=[self.ROW]) as fetch:
            return context_processors.cms_security_alerts(request), fetch

    def test_admin_sees_it_until_the_log_page_is_opened(self):
        context, _ = self.alerts(admin=True)
        html = render_to_string('meters/partials/security_alerts.html', context)
        self.assertIn('พบการสแกนระบบ', html)
        self.assertIn('&lt;b&gt;x', html)   # ข้อความจากผู้โจมตีต้องไม่กลายเป็น HTML
        cache.set(context_processors.alert_seen_key(User(username='boss')), 7)
        context, fetch = self.alerts(admin=True)
        self.assertEqual(context['cms_security_alerts'], [])
        fetch.assert_not_called()   # ใช้ผลที่จำไว้ 1 นาที

    def test_other_users_never_query_or_see_it(self):
        for session in ({}, {'admin': True, 'cms_view_as': {'id': 'x'}}):
            context, fetch = self.alerts(**session)
            self.assertEqual(context, {})
            fetch.assert_not_called()

    def test_query_uses_only_security_events(self):
        conn, cursor = fake_connection(lambda sql, params: [(7, 'scan_blocked', 'u', 'd', NOW)])
        with mock.patch.object(activity_log, 'get_db_connection', return_value=conn):
            self.assertEqual(REAL_FETCH_SECURITY_ALERTS()[0]['label'], 'พบการสแกนระบบ')
        self.assertEqual(cursor.executed[0][1], activity_log.SECURITY_ALERT_ACTIONS)

    def test_opening_the_log_page_clears_it_for_admins_only(self):
        view = import_module('meters.views.activity_log')   # ชื่อใน meters.views ถูกฟังก์ชันทับ
        for admin, seen in ((False, None), (True, 7)):
            request = RequestFactory().get('/log/', headers={'host': 'localhost'})
            request.user, request.session = User(username='boss'), {'cms_permissions': {'activity_log_view': True}}
            with mock.patch.object(view, 'is_cms_admin', return_value=admin), \
                    mock.patch.object(context_processors, 'is_cms_admin', return_value=admin), \
                    mock.patch.object(activity_log, 'fetch_security_alerts', return_value=[self.ROW]), \
                    mock.patch.object(activity_log, 'fetch_log_head', return_value=(7, 0)), \
                    mock.patch.object(activity_log, 'count_activity_log', return_value=0), \
                    mock.patch.object(activity_log, 'fetch_activity_users', return_value=[]):
                html = view.activity_log(request).content.decode()
            self.assertNotIn('data-security-alerts', html)
            self.assertEqual(cache.get(context_processors.alert_seen_key(request.user)), seen)
