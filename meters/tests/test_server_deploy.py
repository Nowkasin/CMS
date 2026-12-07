from unittest import mock

from django.test import SimpleTestCase

from meters.services import db


class DbPasswordTests(SimpleTestCase):
    """เซิร์ฟเวอร์ใช้ DB_PASSWORD_ENC (DPAPI) ก่อน DB_PASSWORD -- ไม่ต่อ SQL Server จริง"""

    def _config(self, values):
        return lambda key, default=None, **kw: values.get(key, default)

    def test_plain_password_when_no_enc(self):
        with mock.patch.object(db, 'config', self._config({'DB_PASSWORD': 'plain'})):
            self.assertEqual(db._db_password(), 'plain')

    def test_enc_wins_and_is_decrypted(self):
        values = {'DB_PASSWORD': 'old', 'DB_PASSWORD_ENC': ' token '}
        with mock.patch.object(db, 'config', self._config(values)), \
                mock.patch('meters.dpapi.unprotect', return_value='secret') as unprotect:
            self.assertEqual(db._db_password(), 'secret')
        unprotect.assert_called_once_with('token')


class CookieNameTests(SimpleTestCase):
    """cookie ของ CMS ใช้ชื่อ cms_* ให้แยกจากระบบ Django อื่นบนโดเมนเดียวกัน (เช่น incd_* ของ Incident)"""

    def test_cookie_names(self):
        from django.conf import settings

        self.assertEqual(settings.SESSION_COOKIE_NAME, 'cms_sessionid')
        self.assertEqual(settings.CSRF_COOKIE_NAME, 'cms_csrftoken')

    def test_login_page_sets_cms_csrf_cookie(self):
        response = self.client.get('/login/')
        self.assertIn('cms_csrftoken', response.cookies)
        self.assertNotIn('csrftoken', response.cookies)


class TrustServerCertTests(SimpleTestCase):
    """ODBC Driver 18 ต้องเปิด TrustServerCertificate เมื่อ certificate ของ SQL Server ไม่ผ่านการตรวจ"""

    BASE = {'DB_HOST': 'h', 'DB_NAME': 'n', 'DB_USER': 'u', 'DB_PASSWORD': 'p'}

    def _connect_string(self, extra):
        values = {**self.BASE, **extra}

        def config(key, default=None, cast=None):
            # แปลง bool แบบเดียวกับ decouple (True/yes/1/on)
            value = values.get(key, default)
            if cast is bool and isinstance(value, str):
                return value.strip().lower() in ('1', 'true', 'yes', 'on')
            return value

        with mock.patch.object(db, 'config', config), \
                mock.patch.object(db.pyodbc, 'connect') as connect:
            db.get_db_connection()
        return connect.call_args.args[0]

    def test_off_by_default(self):
        self.assertNotIn('TrustServerCertificate', self._connect_string({}))

    def test_on_when_set(self):
        conn_str = self._connect_string({'DB_TRUST_SERVER_CERT': 'True',
                                         'DB_ODBC_DRIVER': 'ODBC Driver 18 for SQL Server'})
        self.assertIn('DRIVER={ODBC Driver 18 for SQL Server};', conn_str)
        self.assertTrue(conn_str.endswith('TrustServerCertificate=yes;'))


class StaticFilesRouteTests(SimpleTestCase):
    """waitress บนเซิร์ฟเวอร์ไม่ส่ง static เอง -- Django ส่งจาก STATIC_ROOT โดยไม่ต้องล็อกอิน"""

    def test_served_without_login_and_no_traversal(self):
        import tempfile
        from pathlib import Path

        from config import urls

        route = next(p for p in urls.urlpatterns if getattr(p, 'name', '') == 'static_files')
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / 'a.css').write_text('body{}', encoding='utf-8')
            with mock.patch.dict(route.default_args, {'document_root': root}):
                ok = self.client.get('/static/a.css')
                outside = self.client.get('/static/%2e%2e/manage.py')
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(b''.join(ok.streaming_content), b'body{}')
            self.assertNotEqual(outside.status_code, 200)


class TailwindLocalBuildTests(SimpleTestCase):
    """Tailwind มาจากไฟล์ในโปรเจกต์ (tools/build_css.ps1) -- เซิร์ฟเวอร์ไม่ต้องออกอินเทอร์เน็ต"""

    def test_no_template_loads_the_cdn_and_the_css_exists(self):
        from pathlib import Path

        from django.conf import settings

        base = Path(settings.BASE_DIR)
        offenders = [str(p.relative_to(base)) for p in (base / 'templates').rglob('*.html')
                     if 'cdn.tailwindcss.com' in p.read_text(encoding='utf-8')]
        self.assertEqual(offenders, [])
        css = (base / 'static/meters/css/tailwind.css').read_text(encoding='utf-8')
        self.assertIn('.bg-brand-500', css)


class TemplateCommentTests(SimpleTestCase):
    """{# #} ของ Django ใช้ได้บรรทัดเดียว ถ้าขึ้นบรรทัดใหม่ข้อความจะแสดงบนหน้าเว็บ ให้ใช้ {% comment %} แทน"""

    def test_no_multiline_hash_comments(self):
        from pathlib import Path

        from django.conf import settings

        base = Path(settings.BASE_DIR)
        offenders = []
        for path in (base / 'templates').rglob('*.html'):
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if line.count('{#') > line.count('#}'):
                    offenders.append(f'{path.relative_to(base)}:{number}')
        self.assertEqual(offenders, [])
