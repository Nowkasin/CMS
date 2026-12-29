"""การป้องกันระดับเว็บ: header ความปลอดภัย, CSP และไฟล์อัปโหลดที่แตกแล้วใหญ่ผิดปกติ"""
import io
import re
import zipfile
from pathlib import Path
from types import SimpleNamespace

from unittest import mock

import openpyxl
from django.conf import settings
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import override_settings

from meters.services import excel_import

from meters.permission_middleware import CMSMenuPermissionMiddleware
from meters.forms import XLSX_MARKER, ExcelUploadForm

from .helpers import NoDbTestCase


class SecurityHeaderTests(NoDbTestCase):
    def test_login_page_headers_and_nonce(self):
        resp = self.client.get('/login/', headers={'host': 'localhost'})
        policy = resp.headers['Content-Security-Policy']
        self.assertEqual(resp.headers['X-Frame-Options'], 'DENY')
        self.assertIn("frame-ancestors 'none'", policy)
        nonce = re.search(r"script-src 'self' 'nonce-([^']+)'", policy).group(1)
        self.assertIn(f'<script nonce="{nonce}">', resp.content.decode())

    def test_templates_have_no_script_the_policy_would_block(self):
        for path in Path(settings.BASE_DIR, 'templates').rglob('*.html'):
            text = re.sub(r'{%\s*comment.*?endcomment\s*%}|{#.*?#}', '', path.read_text(encoding='utf-8'), flags=re.S)
            self.assertIsNone(re.search(r'\son[a-z]+\s*=\s*"', text), f'{path.name}: ใช้ data-* กับ ui.js แทน on...=""')
            self.assertNotIn('javascript:', text, path.name)
            for tag in re.findall(r'<script\b[^>]*>', text):
                self.assertTrue('src=' in tag or 'nonce=' in tag, f'{path.name}: {tag} ต้องมี nonce')


class ZipBombTests(NoDbTestCase):
    def form(self, size):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr(XLSX_MARKER, 'x')
            z.writestr('xl/worksheets/sheet1.xml', b'0' * size)
        field = next(iter(ExcelUploadForm.base_fields))
        return ExcelUploadForm({}, {field: SimpleUploadedFile('a.xlsx', buf.getvalue())})

    @override_settings(EXCEL_UPLOAD_MAX_UNZIPPED=1024 * 1024)
    def test_small_file_that_expands_too_much_is_rejected(self):
        bad = self.form(2 * 1024 * 1024)
        self.assertFalse(bad.is_valid())
        self.assertIn('ใหญ่เกินกำหนด', str(bad.errors))
        self.assertTrue(self.form(1000).is_valid())


    def test_sheet_claiming_a_million_blank_rows_is_rejected(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'สัญญาปี 69 น้ำ'
        ws.append([names[0] for names in excel_import.COL_KEYS.values()])
        saved, evil = io.BytesIO(), io.BytesIO()
        wb.save(saved)
        with zipfile.ZipFile(saved) as src, zipfile.ZipFile(evil, 'w') as out:
            for name in src.namelist():
                data = src.read(name)
                if name.endswith('sheet1.xml'):
                    data = re.sub(rb'<dimension[^>]*>', b'<dimension ref="A1:XFD1048576"/>', data)
                    data = data.replace(b'</sheetData>', b'<row r="1048576"><c r="XFD1048576"><v>1</v></c></row></sheetData>')
                out.writestr(name, data)
        with self.assertRaisesMessage(ValueError, 'แถวว่าง'):
            excel_import.parse_excel_staged(evil)


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'sec'}})
class LoginThrottleTests(NoDbTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        for target in ('meters.auth_backend.BuasriLDAPBackend.authenticate', 'meters.signals.activity.log_activity_safe'):
            patcher = mock.patch(target, return_value=None)
            started = patcher.start()
            self.addCleanup(patcher.stop)
            if target.endswith('authenticate'):
                self.ldap = started

    def attempt(self, name):
        return self.client.post('/login/', {'username': name, 'password': 'x'}, headers={'host': 'localhost'})

    @mock.patch('meters.views.auth.check_challenge', new=lambda *args: (True, True))
    def test_fullwidth_spelling_does_not_get_new_attempts(self):
        for _ in range(5):
            self.assertEqual(self.attempt('somchai').status_code, 200)
        calls = self.ldap.call_count
        self.assertEqual(self.attempt('\uff53omchai').status_code, 429)
        self.assertEqual(self.ldap.call_count, calls)

    @mock.patch('meters.views.auth.looks_automated', new=lambda post: False)
    def test_lockout_lasts_the_full_window(self):
        with mock.patch.object(cache, 'set', wraps=cache.set) as saved:
            self.attempt('somchai')
        self.assertTrue(saved.call_args_list)
        self.assertTrue(all(c.args[2] == 15 * 60 for c in saved.call_args_list))


class NoStoreTests(NoDbTestCase):
    def headers_for(self, url_name):
        request = SimpleNamespace(resolver_match=SimpleNamespace(url_name=url_name), user=SimpleNamespace(is_authenticated=True))
        return CMSMenuPermissionMiddleware(lambda r: HttpResponse())(request).headers

    def test_logged_in_pages_are_not_kept_by_the_browser(self):
        self.assertEqual(self.headers_for('meter_list')['Cache-Control'], 'private, no-store')
        self.assertNotIn('Cache-Control', self.headers_for('static_files'))
