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


class UrlPrefixSettingsTests(SimpleTestCase):
    """สองโหมดของ IIS: ส่ง path เต็ม /cms/... (ค่าเริ่มต้น) หรือตัด prefix ออกแบบระบบอื่นบน erpcore"""

    def test_full_path_mode_is_default(self):
        from config.url_prefix import url_prefix_settings

        self.assertEqual(url_prefix_settings('/cms', False), ('cms', '/cms', None))
        self.assertEqual(url_prefix_settings('cms/', False), ('cms', '/cms', None))

    def test_stripped_mode_uses_force_script_name(self):
        from config.url_prefix import url_prefix_settings

        self.assertEqual(url_prefix_settings('/cms', True), ('', '/cms', '/cms'))

    def test_no_prefix_ignores_strip_flag(self):
        from config.url_prefix import url_prefix_settings

        self.assertEqual(url_prefix_settings('', True), ('', '', None))
        self.assertEqual(url_prefix_settings('/', False), ('', '', None))


class StrippedPrefixRequestTests(SimpleTestCase):
    """IIS ส่ง /login/ มา (ตัด /cms แล้ว) -- หน้าต้องเปิดได้ และ redirect ต้องกลับไปที่ /cms/... ไม่วน"""

    def _get(self, path):
        # เรียก WSGIHandler ตัวจริงที่ waitress ใช้ (test client ของ Django ไม่ตั้ง script prefix จาก FORCE_SCRIPT_NAME)
        from wsgiref.util import setup_testing_defaults

        from django.core.handlers.wsgi import WSGIHandler
        from django.urls import set_script_prefix

        environ = {'PATH_INFO': path, 'HTTP_HOST': 'localhost'}
        setup_testing_defaults(environ)
        status = {}

        def start_response(code, headers, exc_info=None):
            status['code'] = int(code.split()[0])
            status['headers'] = dict(headers)

        try:
            body = b''.join(WSGIHandler()(environ, start_response)).decode()
        finally:
            set_script_prefix('/')
        return status['code'], status['headers'], body

    def test_login_page_and_redirect_keep_prefix(self):
        from pathlib import Path

        from django.conf import settings
        from django.test import override_settings

        # ปิดโหมดปรับปรุงระหว่างเทสต์ -- เครื่องพัฒนาที่เปิด maintenance ค้าง (var/maintenance.json) จะได้ 503
        with override_settings(FORCE_SCRIPT_NAME='/cms', STATIC_URL='/cms/static/', CMS_MAINTENANCE_MODE=False,
                               CMS_MAINTENANCE_FLAG_FILE=str(Path(settings.BASE_DIR) / 'var' / 'no-such-flag.json')):
            login_code, _, login_body = self._get('/login/')
            home_code, home_headers, _ = self._get('/')
            _, unknown_headers, _ = self._get('/no-such-page/')
        self.assertEqual(login_code, 200)
        self.assertIn('action="/cms/login/"', login_body)
        self.assertIn('/cms/static/meters/css/tailwind.css', login_body)
        self.assertEqual(home_code, 302)
        self.assertTrue(home_headers['Location'].startswith('/cms/login/'))
        # URL ที่ไม่มีอยู่จริงพาไปหน้าล็อกอินครั้งเดียว และหน้าล็อกอินตอบ 200 จึงไม่วน
        self.assertTrue(unknown_headers['Location'].startswith('/cms/login/'))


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
