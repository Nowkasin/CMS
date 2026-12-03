import io
import json
import os
import tempfile

from django.core.management import call_command
from django.http import HttpResponse
from django.test import RequestFactory, override_settings

from meters.maintenance import (
    BYPASS_COOKIE,
    BYPASS_PARAM,
    MaintenanceModeMiddleware,
    maintenance_state,
)

from .helpers import NoDbTestCase

HOST = {'HTTP_HOST': 'localhost'}


class MaintenanceTests(NoDbTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.flag = os.path.join(tmp.name, 'maintenance.json')
        override = override_settings(
            CMS_MAINTENANCE_FLAG_FILE=self.flag,
            CMS_MAINTENANCE_MODE=False,
            CMS_MAINTENANCE_MESSAGE='',
            CMS_MAINTENANCE_UNTIL='',
            CMS_MAINTENANCE_ALLOW_IPS=['10.0.0.9'],
        )
        override.enable()
        self.addCleanup(override.disable)
        self.view_called = False

    def call(self, path='/meters/', ip='10.0.0.1', cookies=None):
        def view(request):
            self.view_called = True
            self.bypass_flag = getattr(request, 'cms_maintenance_bypass', False)
            return HttpResponse('ok')
        req = RequestFactory().get(path, REMOTE_ADDR=ip, **HOST)
        req.COOKIES.update(cookies or {})
        return MaintenanceModeMiddleware(view)(req)

    def token(self):
        return maintenance_state()['bypass_token']

    def command(self, *args):
        out = io.StringIO()
        call_command('maintenance', *args, stdout=out)
        return out.getvalue()

    def test_off_by_default(self):
        self.assertIsNone(maintenance_state())
        self.assertEqual(self.call().status_code, 200)

    def test_on_shows_503_without_reaching_view(self):
        self.command('on', '--message', 'ปรับปรุงฐานข้อมูล', '--until', '18:00 น.')
        resp = self.call()
        self.assertEqual(resp.status_code, 503)
        self.assertFalse(self.view_called)
        self.assertEqual(resp['Retry-After'], '3600')
        self.assertEqual(resp['Cache-Control'], 'no-store')
        body = resp.content.decode()
        self.assertIn('ปิดปรับปรุงระบบชั่วคราว', body)
        self.assertIn('ปรับปรุงฐานข้อมูล', body)
        self.assertIn('18:00 น.', body)
        # ช่วงปิดปรับปรุงเน็ตอาจล่ม -- หน้านี้ต้องไม่โหลดอะไรจากภายนอก (เคยใช้ Tailwind CDN)
        # ลิงก์ <a> ไปช่องทางติดต่อผู้ดูแลได้ เพราะไม่ได้โหลดตอนเปิดหน้า
        self.assertNotRegex(body, r'src="https?://')
        self.assertNotRegex(body, r'<link[^>]+href="https?://')
        self.assertIn('href="https://erpcore.swu.ac.th/incd/login/"', body)
        self.assertIn('prefers-reduced-motion', body)

    def test_message_is_escaped(self):
        with open(self.flag, 'w', encoding='utf-8') as f:
            json.dump({'message': '<script>alert(1)</script>'}, f)
        body = self.call().content.decode()
        self.assertNotIn('<script>alert(1)</script>', body)

    def test_off_command_restores_access(self):
        self.command('on')
        self.command('off')
        self.assertFalse(os.path.exists(self.flag))
        self.assertEqual(self.call().status_code, 200)

    def test_env_flag_also_enables(self):
        with override_settings(CMS_MAINTENANCE_MODE=True, CMS_MAINTENANCE_MESSAGE='จาก env'):
            resp = self.call()
        self.assertEqual(resp.status_code, 503)
        self.assertIn('จาก env', resp.content.decode())

    def test_empty_or_broken_flag_file_still_enables(self):
        with open(self.flag, 'w', encoding='utf-8') as f:
            f.write('not json')
        self.assertEqual(self.call().status_code, 503)

    def test_allowed_ip_and_static_bypass(self):
        self.command('on')
        self.assertEqual(self.call(ip='10.0.0.9').status_code, 200)
        self.assertEqual(self.call(path='/static/meters/webfonts/Prompt-Bold.ttf').status_code, 200)

    def test_localhost_always_bypasses(self):
        self.command('on')
        self.assertEqual(self.call(ip='127.0.0.1').status_code, 200)
        self.assertTrue(self.bypass_flag)

    def test_bypass_link_sets_cookie_and_hides_token(self):
        self.command('on')
        token = self.token()
        resp = self.call(f'/meters/?page=2&{BYPASS_PARAM}={token}')
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, '/meters/?page=2')
        self.assertEqual(resp.cookies[BYPASS_COOKIE].value, token)
        self.assertTrue(resp.cookies[BYPASS_COOKIE]['httponly'])

    def test_bypass_cookie_shows_real_page(self):
        self.command('on')
        resp = self.call(cookies={BYPASS_COOKIE: self.token()})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(self.view_called)
        self.assertTrue(self.bypass_flag)

    def test_wrong_or_old_token_still_503(self):
        self.command('on')
        old = self.token()
        self.assertEqual(self.call(f'/meters/?{BYPASS_PARAM}=wrong').status_code, 503)
        self.command('on')   # เปิดใหม่ = รหัสใหม่ cookie เก่าใช้ไม่ได้
        self.assertNotEqual(old, self.token())
        self.assertEqual(self.call(cookies={BYPASS_COOKIE: old}).status_code, 503)

    def test_on_again_keeps_message(self):
        self.command('on', '--message', 'เดิม')
        self.command('on')
        self.assertEqual(maintenance_state()['message'], 'เดิม')

    def test_command_prints_bypass_link(self):
        out = self.command('on')
        self.assertIn(f'{BYPASS_PARAM}={self.token()}', out)

    def test_status_command(self):
        self.assertIn('ตามปกติ', self.command('status'))
        self.command('on', '--message', 'abc')
        self.assertIn('abc', self.command('status'))


class StatusPagesTests(NoDbTestCase):
    """404 / no_permission ใช้โครง status_page.html และลิงก์ติดต่อผู้ดูแลจาก partial เดียว"""

    def render(self, template):
        import time
        from django.contrib.auth.models import User
        from django.contrib.sessions.backends.signed_cookies import SessionStore
        from django.shortcuts import render
        from meters.permissions import ACCESS_CHECKED_AT_KEY
        req = RequestFactory().get('/x/', HTTP_HOST='localhost')
        req.user = User(username='bob')
        req.session = SessionStore()
        req.session['cms_permissions'] = {}
        req.session[ACCESS_CHECKED_AT_KEY] = int(time.time())
        return render(req, template).content.decode()

    def test_404_and_no_permission_share_shell_and_contact(self):
        for template, title in (('meters/404.html', 'ไม่พบหน้าที่ต้องการ'),
                                ('meters/no_permission.html', 'ยังไม่ได้รับสิทธิ์ใช้งานเมนู')):
            with self.subTest(template=template):
                body = self.render(template)
                self.assertIn(f'id="status-title" class="text-xl font-bold text-white sm:text-2xl">{title}</h1>', body)
                self.assertIn('href="https://erpcore.swu.ac.th/incd/login/"', body)
                self.assertIn('class="sp-float', body)
                self.assertEqual(body.count('prefers-reduced-motion'), 2)   # โครงกลาง + ภาพเฉพาะหน้า
