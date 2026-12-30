import importlib
import os
import re
import time
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.http import HttpResponse
from django.test import RequestFactory, override_settings
from django.urls import resolve

from meters import permission_middleware
from meters.permissions import ACCESS_CHECKED_AT_KEY, PERMISSION_LABELS

from .helpers import NoDbTestCase

help_view = importlib.import_module('meters.views.help')
HOST = {'HTTP_HOST': 'localhost'}


def make_request(path, permissions):
    req = RequestFactory().get(path, **HOST)
    req.user = User(username='bob')
    req.session = SessionStore()
    req.session['cms_permissions'] = permissions
    req.session[ACCESS_CHECKED_AT_KEY] = int(time.time())
    req.resolver_match = resolve(path)
    return req


class HelpPageTests(NoDbTestCase):
    def test_shows_only_sections_user_can_use(self):
        req = make_request('/help/', {'excel_download': True, 'activity_log_view': True})
        body = help_view.help_page(req).content.decode()
        self.assertIn('ดาวน์โหลด Excel สำหรับตั้งหนี้', body)
        self.assertIn('ประวัติการใช้งาน', body)
        self.assertNotIn('ยกเลิกสัญญา</h2>', body)
        self.assertNotIn('งานประจำเดือน: นำเข้าค่าน้ำ-ค่าไฟ', body)   # ภาพรวมนำเข้าแสดงเฉพาะผู้มีสิทธิ์อัปโหลด

    def test_full_permissions_render_every_demo_and_tour_link(self):
        perms = {perm: True for _k, perm, *_rest in help_view.HELP_SECTIONS}
        perms['dashboard_group'] = True
        body = help_view.help_page(make_request('/help/', perms)).content.decode()
        # prefix ของ class เคอร์เซอร์ในแต่ละภาพสาธิต (partials/help_demo.html)
        cursor_class = {'upload': 'up', 'dashboard': 'db', 'meters': 'mt', 'download': 'dl', 'termination': 'tm'}
        for key, perm, _title, _sum, _url, demo, _steps in help_view.HELP_SECTIONS:
            if perm in (help_view.ADMIN_ONLY, help_view.CAN_ANNOUNCE):
                continue   # ตรวจจากกลุ่มผู้ดูแลระบบจริง -- ดู AdminHelpSectionTests
            self.assertIn(f'id="{key}"', body)
            if demo:
                self.assertIn(f'demo-cursor {cursor_class[demo]}-cursor', body)
        self.assertIn('/upload/?tour=1', body)

    def test_middleware_allows_any_menu_permission(self):
        mw = permission_middleware.CMSMenuPermissionMiddleware(lambda r: HttpResponse())
        self.assertIsNone(mw.process_view(make_request('/help/', {'excel_download': True}), None, (), {}))
        resp = mw.process_view(make_request('/help/', {}), None, (), {})
        self.assertEqual(resp.url, '/no-permission/')


class TourDefinitionTests(NoDbTestCase):
    """ทุก data-tour ที่ tour.js อ้างถึงต้องมีอยู่จริงใน template -- กันเปลี่ยนชื่อแล้วทัวร์ข้ามขั้นเงียบๆ"""

    @staticmethod
    def all_templates():
        html = ''
        for root, _dirs, files in os.walk(os.path.join(settings.BASE_DIR, 'templates', 'meters')):
            for name in files:
                if name.endswith('.html'):
                    html += open(os.path.join(root, name), encoding='utf-8-sig').read()
        # แผงน้ำ/ไฟ (partials/meter_panel.html) สร้าง id และ data-tour จาก {{ prefix }}
        return html + html.replace('{{ prefix }}', 'water') + html.replace('{{ prefix }}', 'electric')

    def test_tour_anchors_exist_in_templates(self):
        js = open(os.path.join(settings.BASE_DIR, 'static', 'meters', 'js', 'tour.js'), encoding='utf-8').read()
        names = set(re.findall(r'\[data-tour="([\w-]+)"\]', js))
        html = self.all_templates()
        missing = sorted(n for n in names if f'data-tour="{n}"' not in html)
        self.assertEqual(missing, [])

    def test_tour_ids_and_attributes_exist_in_templates(self):
        # เป้าที่อ้าง #id / [data-x] / [attr="..."] เดิมของหน้า -- เปลี่ยนชื่อแล้วทัวร์จะข้ามขั้นเงียบๆ เช่นกัน
        js = open(os.path.join(settings.BASE_DIR, 'static', 'meters', 'js', 'tour.js'), encoding='utf-8').read()
        block = js.split('var TOURS = {', 1)[1].split('\n  };', 1)[0]
        targets = ' '.join(re.findall(r'target: \[(.*?)\], title', block))
        html = self.all_templates()
        wanted = {f'id="{i}"' for i in re.findall(r'#([\w-]+)', targets)}
        wanted |= set(re.findall(r'\[(data-[\w-]+)\]', targets))
        wanted |= {f'{a}="{v}' for a, v in re.findall(r'\[([\w-]+)\^?="([^"]+)"\]', targets) if a != 'data-tour'}
        self.assertGreater(len(wanted), 40)
        self.assertEqual(sorted(w for w in wanted if w not in html), [])

    def test_upload_tour_stepper_has_four_direct_steps(self):
        # ทัวร์หน้า step1 ชี้ขั้น 2–4 ด้วย [data-tour="stepper"] > :nth-child(n) -- ลูกตรงของกริดต้องเป็นขั้นละ 1 element
        from html.parser import HTMLParser
        from django.template.loader import render_to_string
        from meters.views.steppage import STEP_LABELS
        html = render_to_string('meters/stepper.html', {'step_labels': STEP_LABELS, 'current_step': 1})

        class Children(HTMLParser):
            depth = None
            level = 0
            count = 0

            def handle_starttag(self, tag, attrs):
                self.level += 1
                if self.depth is not None and self.level == self.depth + 1:
                    self.count += 1
                if ('data-tour', 'stepper') in attrs:
                    self.depth = self.level

            def handle_endtag(self, tag):
                if self.depth is not None and self.level == self.depth:
                    self.depth = -99
                self.level -= 1

        parser = Children()
        parser.feed(html)
        self.assertEqual(parser.count, 4)

    def test_tour_pages_are_real_url_names(self):
        js = open(os.path.join(settings.BASE_DIR, 'static', 'meters', 'js', 'tour.js'), encoding='utf-8').read()
        block = js.split('var TOURS = {', 1)[1].split('\n  };', 1)[0]
        pages = re.findall(r'^    (\w+): \[', block, re.M)
        from django.urls import get_resolver
        # เช็กแค่ว่าชื่อ URL มีอยู่จริง (data-page ของ body ใช้ url_name) ไม่ต้องรู้ kwargs ของแต่ละหน้า
        url_names = {k for k in get_resolver().reverse_dict.keys() if isinstance(k, str)}
        for page in pages:
            with self.subTest(page=page):
                self.assertIn(page, url_names)
        self.assertGreater(len(pages), 10)

    def test_space_comparison_tour_anchors_exist(self):
        # ทัวร์หน้าพื้นที่อ้าง id/aria-label เดิมแทน data-tour -- ตรวจว่ายังมีในเทมเพลตของหน้านั้น
        base = os.path.join(settings.BASE_DIR, 'templates', 'meters')
        html = ''.join(open(os.path.join(base, *p), encoding='utf-8').read() for p in (
            ('space_period_comparison.html',),
            ('partials', 'space_period_comparison.html'),
            ('partials', 'space_profile_tabs.html'),
        ))
        for anchor in ('aria-label="ประเภทข้อมูลพื้นที่"', 'id="comparison-title"',
                       'aria-label="กรองตามการเปลี่ยนแปลง"', 'id="comparison-search"',
                       'aria-label="รายการเปรียบเทียบรอบ"'):
            with self.subTest(anchor=anchor):
                self.assertIn(anchor, html)


class AdminHelpSectionTests(NoDbTestCase):
    def test_permission_section_only_for_admins(self):
        from django.test import override_settings
        from meters.tests.test_ct import make_request
        from meters.views import help as help_view
        admin_id = '9B148353-6383-40D7-B3B8-F04FC8C5A4C5'
        with override_settings(CMS_ADMIN_GROUP_IDS=[admin_id]), \
                mock.patch.object(help_view, 'fetch_cms_groups', return_value=[]):
            req = make_request('get', '/help/')
            req.session['cms_permissions'] = {'invoice_print': True}
            req.session['cms_groups'] = [{'id': 'X', 'name': 'staff'}]
            self.assertNotIn('สิทธิ์เมนูตามกลุ่ม', help_view.help_page(req).content.decode())
            req.session['cms_groups'] = [{'id': admin_id, 'name': 'Admin'}]
            body = help_view.help_page(req).content.decode()
            self.assertIn('สิทธิ์เมนูตามกลุ่ม (ผู้ดูแลระบบ)', body)
            # ผู้ดูแลนอกหน่วยงานที่ตั้งประกาศได้ ไม่เห็นหัวข้อประกาศ
            self.assertNotIn('id="announce"', body)
            with override_settings(CMS_ANNOUNCE_DEPT_CODES=['5029']):
                req.session['cms_dept_code'] = '5029'
                self.assertIn('id="announce"', help_view.help_page(req).content.decode())


class MyAccessTests(NoDbTestCase):
    ADMIN_ID = '9B148353-6383-40D7-B3B8-F04FC8C5A4C5'

    def page(self, permissions, groups, fetch, **session):
        req = make_request('/help/', permissions)
        req.session['cms_groups'] = groups
        for key, value in session.items():
            req.session[key] = value
        with override_settings(CMS_ADMIN_GROUP_IDS=[self.ADMIN_ID]), \
                mock.patch.object(help_view, 'fetch_cms_groups', fetch):
            body = help_view.help_page(req).content.decode()
        return body.split('id="my-access"', 1)[1].split('id="legend"', 1)[0]

    def test_every_menu_is_listed(self):
        self.assertEqual({c[0] for c in help_view.CAPABILITIES} - {help_view.ADMIN_ONLY, help_view.CAN_ANNOUNCE},
                         set(PERMISSION_LABELS) - {'dashboard_group'})

    def test_user_sees_only_own_access(self):
        fetch = mock.Mock()
        # dashboard_view ไม่มีเมนูแม่ และ system_settings ไม่ใช่ผู้ดูแล = เปิดจริงไม่ได้ ต้องไม่บอกว่าทำได้
        body = self.page({'excel_upload': True, 'dashboard_view': True, 'system_settings': True},
                         [{'id': 'X', 'name': 'ค่าสาธารณูปโภค'}], fetch)
        self.assertIn('กลุ่มของคุณ: ค่าสาธารณูปโภค', body)
        self.assertIn('นำเข้าเลขอ่าน', body)
        for text in ('แก้เลขอ่านรายเดือน', 'ยกเลิกสัญญา', 'ตั้งค่าระบบ', 'เทียบสิทธิ์ทุกกลุ่ม'):
            self.assertNotIn(text, body)
        fetch.assert_not_called()

    def test_admin_matrix(self):
        admin = [{'id': self.ADMIN_ID, 'name': 'Admin'}]
        fetch = mock.Mock(return_value=[
            {'id': 'X', 'name': 'กลุ่มทดสอบ', 'permissions': {'dashboard_view': True, 'system_settings': True}},
            {'id': self.ADMIN_ID, 'name': 'Admin', 'permissions': {'system_settings': True}}])
        self.assertIn('กลุ่มทดสอบ', self.page({'invoice_print': True}, admin, fetch))
        req = make_request('/help/', {})
        req.session['cms_groups'] = admin
        with override_settings(CMS_ADMIN_GROUP_IDS=[self.ADMIN_ID]), \
                mock.patch.object(help_view, 'fetch_cms_groups', fetch):
            rows = dict(help_view._group_matrix(req.session)['rows'])
        self.assertEqual(rows['กรอกและแก้เลขอ่านรายเดือนบนหน้าเว็บ (รอบที่ตั้งหนี้แล้วแก้ไม่ได้)'], [False, False])
        self.assertEqual(rows['ตั้งค่าระบบ และเปิด/ปิดรอบข้อมูลพื้นที่'], [False, True])
        self.assertEqual(rows['ให้หรือถอนสิทธิ์เมนูของกลุ่ม'], [False, True])

    def test_matrix_hidden_while_simulating_and_survives_db_error(self):
        admin = [{'id': self.ADMIN_ID, 'name': 'Admin'}]
        body = self.page({'invoice_print': True}, admin, mock.Mock(), cms_view_as={'id': 'X', 'name': 'x', 'permissions': {}})
        self.assertNotIn('เทียบสิทธิ์ทุกกลุ่ม', body)
        with self.assertLogs('meters.views.help', 'ERROR'):
            body = self.page({'invoice_print': True}, admin, mock.Mock(side_effect=RuntimeError('db')))
        self.assertIn('ดึงสิทธิ์ของกลุ่มไม่สำเร็จ', body)


class ThemeAndSpotlightTests(NoDbTestCase):
    """ปุ่มโหมดกลางคืนและ nav ที่ spotlight อ้างตำแหน่ง ต้องอยู่ทุกหน้าที่ extends base.html"""

    def test_base_has_theme_toggle_and_relative_nav(self):
        body = help_view.help_page(make_request('/help/', {'excel_download': True})).content.decode()
        self.assertIn('id="themeToggle"', body)
        self.assertIn('meters/js/theme.js', body)
        self.assertIn("localStorage.getItem('cms.theme')", body)
        self.assertIn('<nav class="relative flex', body)


class DarkModeCssTests(NoDbTestCase):
    """กฎโหมดกลางคืนสร้างจาก class ที่ใช้จริง -- กันกรณีเพิ่มสีใหม่แล้วลืม build จนตัวอักษรกลืนพื้น"""

    def test_generated_rules_cover_every_colour_class_and_skip_light_islands(self):
        import importlib.util
        import pathlib
        root = pathlib.Path(__file__).resolve().parents[2]
        spec = importlib.util.spec_from_file_location('dark_mode_css', root / 'tools' / 'dark_mode_css.py')
        gen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gen)
        css = (root / 'tools' / 'tailwind.input.css').read_text(encoding='utf-8')
        expected = gen.rules_for(gen.scan())
        self.assertTrue(expected)
        missing = [r for r in expected if r not in css]
        self.assertEqual(missing, [], 'รัน .\tools\build_css.ps1 ใหม่')
        self.assertIn(':not(.demo *', expected[0])
        # ข้อความสีแบรนด์ (#006767) มืดเกินบนพื้นกลางคืน ต้องถูกทำให้สว่าง
        self.assertTrue(any('.text-brand-500' in r for r in expected))

    def test_text_on_strong_background_keeps_day_colour(self):
        """ข้อความเข้มบนพื้นทึบ (เช่น bg-amber-400) ต้องไม่ถูกแปลงเป็นสีอ่อนจนกลืนพื้น"""
        css = (__import__('pathlib').Path(__file__).resolve().parents[2] / 'tools' / 'tailwind.input.css').read_text(encoding='utf-8')
        rule = next(line for line in css.splitlines() if 'html.dark .text-amber-800' in line)
        self.assertIn('.bg-amber-400 *', rule)
        self.assertIn('.bg-amber-400,', rule)
