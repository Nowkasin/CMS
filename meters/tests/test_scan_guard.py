"""บล็อกเครื่องมือสแกน (ZAP) โดยไม่กระทบคนที่พิมพ์ผิดหรือล็อกอินอยู่แล้ว"""
from types import SimpleNamespace
from unittest import mock

from django.core.cache import cache
from django.http import HttpResponse
from django.test import RequestFactory, override_settings

from meters import scan_guard
from meters.services import activity_log

from .helpers import NoDbTestCase

IP = '10.9.9.9'


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'scan'}})
class ScanGuardTests(NoDbTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        for name, target in (('ldap', 'meters.auth_backend.BuasriLDAPBackend.authenticate'),
                             ('log', 'meters.services.activity_log.log_activity_safe'),
                             ('users', 'meters.services.activity_log.fetch_users_by_ip'),
                             ('dns', 'meters.scan_guard.socket.gethostbyaddr')):
            patcher = mock.patch(target, return_value=None)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.users.return_value = ['สมชาย ใจดี (somchai)']
        self.dns.return_value = ('PC-TEST', [], [IP])

    def login(self, name, ip=IP):
        return self.client.post('/login/', {'username': name, 'password': 'x'},
                                REMOTE_ADDR=ip, headers={'host': 'localhost'})

    def get(self, path, ip=IP):
        return self.client.get(path, REMOTE_ADDR=ip, headers={'host': 'localhost'})

    def test_zap_usernames_are_blocked_with_one_log_row_and_no_ldap(self):
        names = ['c:/', 'c:\\', 'WEB-INF/web.xml', 'WEB-INF\\web.xml', '/WEB-INF/web.xml', "' OR 1=1 --", '<script>']
        codes = [self.login(n).status_code for n in names]
        self.assertEqual(codes, [200] * 5 + [429] * 2)
        self.ldap.assert_not_called()
        self.assertEqual(self.log.call_count, 1)
        self.assertEqual(self.log.call_args.args[0], 'scan_blocked')
        self.assertIn('PC-TEST', self.log.call_args.kwargs['detail'])
        self.assertIn('สมชาย ใจดี (somchai)', self.log.call_args.kwargs['detail'])
        self.assertEqual(self.get('/login/').status_code, 429)
        self.assertEqual(self.get('/login/', ip='10.9.9.8').status_code, 200)

    def test_normal_typos_are_not_attacks(self):
        for name in ('somchai.j', 'somchai@g.swu.ac.th', 'หนทแ้ฟร/', '', None):
            self.assertFalse(scan_guard.is_attack_username(name), name)

    def test_guessing_urls_is_blocked(self):
        codes = [self.get(f'/no-such-{i}.php').status_code for i in range(21)]
        self.assertEqual(codes, [302] * 20 + [429])

    def test_missing_static_files_are_not_counted(self):
        for i in range(21):
            self.get(f'/static/no-such-{i}.css')
        self.assertEqual(self.get('/login/').status_code, 200)

    def test_localhost_is_never_blocked(self):
        for _ in range(8):
            self.assertEqual(self.login('c:/', ip='127.0.0.1').status_code, 200)

    def test_logged_in_user_on_the_same_ip_keeps_working(self):
        cache.set(f'cms-scan:{IP}', 99, 60)
        request = RequestFactory().get('/', REMOTE_ADDR=IP)
        guard = scan_guard.ScanGuardMiddleware(lambda r: HttpResponse('ok'))
        request.user = SimpleNamespace(is_authenticated=True, get_username=lambda: 'somchai')
        self.assertEqual(guard(request).status_code, 200)
        request.user = SimpleNamespace(is_authenticated=False)
        self.assertEqual(guard(request).status_code, 429)

    def test_logged_in_scanner_is_blocked_and_named(self):
        def request(path, name):
            r = RequestFactory().get(path, REMOTE_ADDR=IP)
            r.user = SimpleNamespace(is_authenticated=True, get_username=lambda: name)
            return r
        for i in range(20):
            scan_guard.count_missing_page(request(f'/x{i}.php', 'badguy'))
        self.assertTrue(scan_guard.is_blocked(request('/', 'badguy')))
        self.assertFalse(scan_guard.is_blocked(request('/', 'somchai')))
        self.assertEqual(self.log.call_args.args, ('scan_blocked', 'badguy'))

    def test_repeated_and_browser_made_requests_are_not_counted(self):
        for i in range(25):
            self.get('/old-bookmark/')
            self.get(f'/.well-known/{i}.json')
        self.assertEqual(self.get('/login/').status_code, 200)

    def test_name_lookup_failure_still_blocks_and_logs(self):
        self.users.side_effect = RuntimeError('db down')
        self.dns.side_effect = OSError
        with self.assertLogs('meters.scan_guard', 'ERROR'):
            for _ in range(5):
                self.login('c:/')
        self.assertEqual(self.log.call_count, 1)
        self.assertEqual(self.get('/login/').status_code, 429)


class UsersByIpTests(NoDbTestCase):
    def test_returns_full_names_and_keeps_unknown_ids(self):
        conn = mock.MagicMock()
        cursor = conn.cursor.return_value
        cursor.fetchall.side_effect = [[('Somchai',), ('ghost',)], [('somchai', 'สมชาย', 'ใจดี')]]
        with mock.patch('meters.services.activity_log.get_db_connection', return_value=conn):
            self.assertEqual(activity_log.fetch_users_by_ip(IP), ['สมชาย ใจดี (Somchai)', 'ghost'])
        self.assertIn(f'%IP {IP}', cursor.execute.call_args_list[0].args)
        conn.close.assert_called_once()
