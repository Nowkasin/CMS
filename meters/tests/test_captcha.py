"""CAPTCHA หน้าล็อกอิน -- ขึ้นหลังผิด 3 ครั้ง และไม่ส่งรหัสผ่านไป LDAP จนกว่าจะตอบถูก"""
import re
from unittest import mock

from django.core.cache import cache
from django.test import override_settings

from meters import captcha

from .helpers import NoDbTestCase


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'captcha'}})
class LoginCaptchaTests(NoDbTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        for name, target in (('ldap', 'meters.auth_backend.BuasriLDAPBackend.authenticate'),
                             ('log', 'meters.signals.activity.log_activity_safe'),
                             ('who', 'meters.scan_guard.describe_ip')):
            patcher = mock.patch(target, return_value=None)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    def post(self, name='somchai', **extra):
        return self.client.post('/login/', {'username': name, 'password': 'x', **extra}, headers={'host': 'localhost'})

    def fail_three_times(self):
        pages = [self.post().content.decode() for _ in range(3)]
        self.assertEqual(['captcha_id' in page for page in pages], [False, False, True])
        return pages[-1]

    @staticmethod
    def read(page):
        token = re.search(r'name="captcha_id" value="([^"]+)"', page)[1]
        return token, cache.get(f'cms-captcha:{token}')

    def test_appears_after_three_failures_and_stops_ldap_until_answered(self):
        page = self.fail_three_times()
        self.assertEqual(self.ldap.call_count, 3)
        self.assertIn('value="somchai"', self.post().content.decode())   # ไม่ตอบ
        token, answer = self.read(page)
        wrong = self.post(captcha_id=token, captcha='x' + answer).content.decode()
        self.assertIn('รหัสยืนยันไม่ถูกต้อง', wrong)
        self.assertEqual(self.ldap.call_count, 3)
        token, answer = self.read(wrong)
        self.post(captcha_id=token, captcha=answer)
        self.assertEqual(self.ldap.call_count, 4)

    def test_page_gives_no_hint(self):
        page = self.fail_three_times()
        self.assertNotIn(self.read(page)[1], re.sub(r'base64,[^"]+', '', page).lower())
        self.assertNotIn('บวก', page)

    def test_answer_works_once(self):
        token, answer = self.read(self.fail_three_times())
        self.post(captcha_id=token, captcha=answer)
        self.post(captcha_id=token, captcha=answer)
        self.assertEqual(self.ldap.call_count, 4)

    def test_other_people_on_the_same_ip_are_not_asked(self):
        self.fail_three_times()
        self.assertNotIn('captcha_id', self.post('alice').content.decode())

    def test_trying_many_names_from_one_ip_is_asked(self):
        pages = [self.post(f'user{i}').content.decode() for i in range(11)]
        self.assertNotIn('captcha_id', pages[8])
        self.assertIn('captcha_id', pages[10])
        self.assertEqual(self.ldap.call_count, 10)

    def test_asking_for_new_pictures_forever_is_locked(self):
        self.fail_three_times()
        codes = [self.post().status_code for _ in range(28)]
        self.assertEqual(codes, [200] * 27 + [429])
        self.assertEqual(self.ldap.call_count, 3)

    def logged(self, action):
        return [call for call in self.log.call_args_list if call.args[0] == action]

    def test_wrong_answers_and_the_lock_are_in_the_activity_log(self):
        token, answer = self.read(self.fail_three_times())
        self.post()   # ไม่ได้กรอก ไม่นับว่าตอบผิด
        self.assertEqual(self.logged('login_captcha_failed'), [])
        token, answer = self.read(self.post(captcha_id=token, captcha='1').content.decode())
        self.assertEqual(self.logged('login_captcha_failed')[0].args[1], 'somchai')
        self.assertEqual(self.logged('login_locked'), [])
        with mock.patch('meters.views.auth.check_captcha', return_value=True):
            for _ in range(5):
                self.post()
        locked = self.logged('login_locked')
        self.assertEqual(len(locked), 1)
        self.assertIn('พักบัญชีนี้', locked[0].kwargs['detail'])
        self.assertNotIn(answer, str(self.log.call_args_list).lower())

    def test_ip_lock_is_logged_once_with_who_used_it(self):
        self.who.return_value = 'ผู้ที่เคยเข้าสู่ระบบ: สมชาย ใจดี'
        for i in range(35):
            self.post(f'user{i}')
        locked = self.logged('login_locked')
        self.assertEqual(len(locked), 1)
        self.assertIn('สมชาย ใจดี', locked[0].kwargs['detail'])

    def test_only_a_developer_machine_is_never_locked(self):
        def last_code(ip, debug):
            cache.clear()
            with self.settings(DEBUG=debug):
                return [self.client.post('/login/', {'username': 'somchai', 'password': 'x'}, REMOTE_ADDR=ip,
                                         headers={'host': 'localhost'}).status_code for _ in range(32)][-1]
        self.assertEqual(last_code('127.0.0.1', True), 200)
        self.assertEqual(last_code('127.0.0.1', False), 429)
        self.assertEqual(last_code('10.0.0.5', True), 429)

    def test_answer_ignores_case_and_spaces_but_not_junk(self):
        for change, expected in ((str.upper, True), (lambda c: f' {c[:2]} {c[2:]} ', True), (lambda c: c[:-1], False),
                                 (lambda c: '', False), (lambda c: None, False)):
            made = captcha.new_captcha()
            code = cache.get(f'cms-captcha:{made["id"]}')
            self.assertRegex(code, r'^(?=.*\d)(?=.*[a-z])[a-z\d]{5}$')
            self.assertIs(captcha.check_captcha(made['id'], change(code)), expected)
        for token in (None, '', '../x', 'ไทย', 'a' * 65):
            self.assertFalse(captcha.check_captcha(token, 'x'))
