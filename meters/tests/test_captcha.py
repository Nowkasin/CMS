"""CAPTCHA หน้าล็อกอิน -- ขึ้นหลังผิด 3 ครั้ง และไม่ส่งรหัสผ่านไป LDAP จนกว่าจะตอบถูก"""
import hashlib
import io
import json
import re
import time
from unittest import mock
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs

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
                             ('who', 'meters.scan_guard.describe_ip'),
                             ('automated', 'meters.views.auth.looks_automated')):   # ตัวจริงทดสอบใน AutomationTests
            patcher = mock.patch(target, return_value=None)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    def post(self, name='somchai', **extra):
        with mock.patch.object(captcha, 'WORK_BITS', 0):
            return self.client.post('/login/', {'username': name, 'password': 'x', 'captcha_work': '0', **extra},
                                    headers={'host': 'localhost'})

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
        with mock.patch('meters.views.auth.check_challenge', return_value=(True, True)):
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


@override_settings(TURNSTILE_SITE_KEY='site-key', TURNSTILE_SECRET_KEY='secret-key',
                   TURNSTILE_EXPECTED_HOSTNAME='erpcore.swu.ac.th',
                   CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'turnstile'}})
class TurnstileTests(NoDbTestCase):
    """Cloudflare ถูก mock ทั้งหมด"""

    def setUp(self):
        super().setUp()
        cache.clear()
        for name, target in (('ldap', 'meters.auth_backend.BuasriLDAPBackend.authenticate'),
                             ('log', 'meters.signals.activity.log_activity_safe'),
                             ('automated', 'meters.views.auth.looks_automated'),
                             ('urlopen', 'meters.captcha.urlopen')):
            patcher = mock.patch(target, return_value=None)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    def post(self, **extra):
        with mock.patch.object(captcha, 'WORK_BITS', 0):
            return self.client.post('/login/', {'username': 'somchai', 'password': 'x', 'captcha_work': '0', **extra},
                                    headers={'host': 'localhost'}).content.decode()

    def answer(self, **result):
        self.urlopen.side_effect = lambda *args, **kwargs: io.BytesIO(json.dumps(result).encode())

    def fail_three_times(self):
        return [self.post() for _ in range(3)][-1]

    def test_widget_replaces_the_picture(self):
        page = self.fail_three_times()
        self.assertIn('data-sitekey="site-key" data-action="cms_login"', page)
        self.assertIn('https://challenges.cloudflare.com/turnstile/v0/api.js', page)
        self.assertNotIn('captcha_id', page)
        self.assertNotIn('secret-key', page)
        self.urlopen.assert_not_called()

    def test_ldap_waits_for_cloudflare(self):
        self.fail_three_times()
        self.post()                                      # ไม่ได้ยืนยัน
        self.answer(success=False, **{'error-codes': ['timeout-or-duplicate']})
        self.assertIn('รหัสยืนยันไม่ถูกต้อง', self.post(**{'cf-turnstile-response': 'tok.1'}))
        self.assertEqual(self.ldap.call_count, 3)
        self.answer(success=True, hostname='erpcore.swu.ac.th', action='cms_login')
        self.post(**{'cf-turnstile-response': 'tok.2'})
        self.assertEqual(self.ldap.call_count, 4)
        sent = parse_qs(self.urlopen.call_args.args[0].data.decode())
        self.assertEqual(sent, {'secret': ['secret-key'], 'response': ['tok.2']})   # ไม่มีชื่อผู้ใช้หรือ IP

    def test_a_token_from_another_system_is_refused(self):
        self.fail_three_times()
        ours = {'hostname': 'erpcore.swu.ac.th', 'action': 'cms_login'}
        for change in ({'action': 'sss_gate'}, {'hostname': '127.0.0.1'}, {'action': None}, {'hostname': None}):
            with self.subTest(change=change), self.assertLogs('meters.captcha', 'WARNING'):
                self.answer(success=True, **ours | change)
                page = self.post(**{'cf-turnstile-response': 'tok'})
                self.assertIn('data-sitekey', page)   # ไม่สลับไปใช้ภาพ
        self.assertEqual(self.ldap.call_count, 3)

    def test_picture_is_used_while_cloudflare_or_our_key_is_broken(self):
        broken = (URLError('down'), TimeoutError(),
                  HTTPError('u', 400, 'bad', {}, io.BytesIO(b'{"success":false,"error-codes":["invalid-input-secret"]}')),
                  HTTPError('u', 502, 'bad', {}, io.BytesIO(b'<html>')))
        for error in broken:
            with self.subTest(error=error):
                cache.clear()
                self.ldap.reset_mock()
                self.fail_three_times()
                self.urlopen.side_effect = error
                with self.assertLogs('meters.captcha', 'ERROR') as logs:
                    page = self.post(**{'cf-turnstile-response': 'tok'})
                self.assertNotIn('secret-key', str(logs.output))
                self.assertEqual(self.ldap.call_count, 3)
                token = re.search(r'name="captcha_id" value="([^"]+)"', page)[1]
                self.post(captcha_id=token, captcha=cache.get(f'cms-captcha:{token}'))
                self.assertEqual(self.ldap.call_count, 4)

    def test_a_strange_token_cannot_switch_to_the_weaker_picture(self):
        self.fail_three_times()
        for token in ('a b', 'ไทย', 'x' * 2049, '"}'):
            self.assertIn('data-sitekey', self.post(**{'cf-turnstile-response': token}))
        self.urlopen.assert_not_called()
        self.urlopen.side_effect = HTTPError('u', 400, 'bad', {}, io.BytesIO(b'{"success":false,"error-codes":["bad-request"]}'))
        self.assertIn('data-sitekey', self.post(**{'cf-turnstile-response': 'tok'}))
        self.assertEqual(self.ldap.call_count, 3)


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'automation'}})
class AutomationTests(NoDbTestCase):
    """ช่องล่อ เวลากรอกฟอร์ม และโจทย์คำนวณ"""

    def setUp(self):
        super().setUp()
        cache.clear()
        for name, target in (('ldap', 'meters.auth_backend.BuasriLDAPBackend.authenticate'),
                             ('log', 'meters.signals.activity.log_activity_safe')):
            patcher = mock.patch(target, return_value=None)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    def stamp(self, seconds_ago):
        with mock.patch.object(captcha.time, 'time', return_value=time.time() - seconds_ago):
            return captcha.form_stamp()

    def post(self, ip='127.0.0.1', **data):
        return self.client.post('/login/', {'username': 'somchai', 'password': 'x', **data}, REMOTE_ADDR=ip,
                                headers={'host': 'localhost'}).content.decode()

    def test_a_person_logs_in_without_noticing(self):
        page = self.client.get('/login/', headers={'host': 'localhost'}).content.decode()
        self.assertIn('name="contact_note"', page)
        self.assertRegex(page, r'name="form_stamp" value="[^"]+"')
        self.assertNotIn('captcha_id', self.post(form_stamp=self.stamp(5), contact_note=''))
        self.assertNotIn('captcha_id', self.post(form_stamp=self.stamp(20 * 60 * 60)))   # เปิดหน้าค้างข้ามคืน
        self.assertEqual(self.ldap.call_count, 2)

    def test_scripts_are_asked_on_the_first_try(self):
        forged = f'{time.time() - 99:.1f}:' + self.stamp(5).partition(':')[2]
        for data in ({}, {'form_stamp': self.stamp(0)}, {'form_stamp': 'x'}, {'form_stamp': forged},
                     {'form_stamp': self.stamp(5), 'contact_note': 'spam'}):
            with self.subTest(data=data):
                self.assertIn('captcha_id', self.post(**data))
        self.ldap.assert_not_called()

    def test_someone_flagged_by_mistake_can_still_log_in(self):
        token = re.search(r'name="captcha_id" value="([^"]+)"', self.post(contact_note='autofill'))[1]
        work = next(n for n in range(10**8)
                    if int.from_bytes(hashlib.sha256(f'{token}:{n}'.encode()).digest()[:4]) >> (32 - captcha.WORK_BITS) == 0)
        self.post(contact_note='autofill', form_stamp=self.stamp(5), captcha_id=token, captcha_work=str(work),
                  captcha=cache.get(f'cms-captcha:{token}'))
        self.assertEqual(self.ldap.call_count, 1)

    def test_a_wrong_answer_is_refused_even_when_the_second_try_looks_human(self):
        token = re.search(r'name="captcha_id" value="([^"]+)"', self.post(contact_note='bot'))[1]
        page = self.post(form_stamp=self.stamp(5), captcha_id=token, captcha='wrong', captcha_work='1')
        self.assertIn('รหัสยืนยันไม่ถูกต้อง', page)
        self.ldap.assert_not_called()

    def test_the_right_letters_without_the_work_are_refused(self):
        for work in ('', 'x', '-1', '1' * 13, 'ไทย'):
            made = captcha.new_captcha()
            post = {'captcha_id': made['id'], 'captcha': cache.get(f'cms-captcha:{made["id"]}'), 'captcha_work': work}
            self.assertEqual(captcha.check_challenge(post), (False, True))
            self.assertIsNone(cache.get(f'cms-captcha:{made["id"]}'))   # ภาพเดิมใช้ซ้ำไม่ได้
        made = captcha.new_captcha()
        wrong = next(n for n in range(99) if not captcha._work_done(made['id'], str(n)))
        self.assertFalse(captcha._work_done(made['id'], str(wrong)))

    def test_scripts_from_many_ips_raise_the_level(self):
        with mock.patch('meters.scan_guard.count_site_attack') as count:
            self.post(ip='10.1.1.5')
        count.assert_called_once()
