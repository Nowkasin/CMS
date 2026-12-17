"""โหมดสาธิตการนำเข้า (steppage.upload_demo) -- ต้องไม่บันทึกลงฐานข้อมูลและไม่ปนกับไฟล์จริงที่อัปโหลดค้างไว้"""
import importlib
import re
from unittest import mock

from django.urls import reverse

from meters import services
from meters.log_middleware import EXCLUDE
from meters.permissions import URL_PERMISSION_MAP

from .helpers import NoDbTestCase
from .test_views import make_request

steppage = importlib.import_module('meters.views.steppage')
REAL = {'filename': 'real.xlsx', 'billing_period': 'x', 'rows': [{'idx': 1}], 'summary': {}}


class UploadDemoTests(NoDbTestCase):
    def start(self, session=None):
        req = make_request('post', '/upload/demo/')
        if session:
            req.session.update(session)
        resp = steppage.upload_demo(req)
        return req, resp

    def follow(self, req, view, method='get', data=None):
        nxt = make_request(method, '/x/', data)
        nxt.session = req.session
        return nxt, view(nxt)

    def test_get_does_not_start_demo(self):
        req = make_request('get', '/upload/demo/')
        steppage.upload_demo(req)
        self.assertNotIn(steppage.DEMO_FLAG, req.session)

    def test_full_walkthrough_never_saves(self):
        req, resp = self.start()
        self.assertEqual(resp.url, reverse('step2'))
        with mock.patch.object(services, 'commit_staged_rows') as commit:
            _r, review = self.follow(req, steppage.step2_review)
            body = review.content.decode()
            self.assertIn('data-upload-demo', body)
            self.assertIn('ร้านข้าวมันไก่ตัวอย่าง', body)
            self.assertIn('data-tour="next"', body)   # ไม่มีแถว error ทัวร์จึงพาไปขั้น 3 ได้

            _r, confirm = self.follow(req, steppage.step3_confirm)
            self.assertIn('โหมดสาธิต', confirm.content.decode())

            _r, saved = self.follow(req, steppage.step3_confirm, 'post', {'confirm': 'on'})
            self.assertEqual(saved.url, reverse('step4'))

            _r, done = self.follow(req, steppage.step4_done)
            body = done.content.decode()
        commit.assert_not_called()
        self.assertIn('data-upload-demo', body)
        stats = req.session['demo_committed']['stats']
        self.assertEqual((stats['meter_ok'], stats['meter_reused'], stats['skipped']), (4, 1, 1))

    def test_demo_needs_the_confirm_tick_like_the_real_flow(self):
        req, _ = self.start()
        _r, resp = self.follow(req, steppage.step3_confirm, 'post', {})
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('demo_committed', req.session)

    def test_real_pending_upload_is_kept_and_untouched(self):
        req, _ = self.start({'staged': REAL})
        _r, review = self.follow(req, steppage.step2_review)
        self.assertNotIn('real.xlsx', review.content.decode())
        self.follow(req, steppage.step3_confirm, 'post', {'confirm': 'on'})
        self.assertEqual(req.session['staged'], REAL)
        # ออกจากโหมดสาธิตด้วย restart -- ไฟล์จริงยังอยู่ ไม่ถูกล้าง
        self.follow(req, steppage.restart, 'post')
        self.assertEqual(req.session['staged'], REAL)
        self.assertNotIn(steppage.DEMO_FLAG, req.session)
        self.assertNotIn('demo_staged', req.session)

    def test_opening_upload_page_leaves_demo(self):
        req, _ = self.start()
        self.follow(req, steppage.step1_upload)
        for key in (steppage.DEMO_FLAG,) + steppage.DEMO_KEYS:
            self.assertNotIn(key, req.session)
        _r, resp = self.follow(req, steppage.step2_review)
        self.assertEqual(resp.url, reverse('step1'))

    def test_real_flow_has_no_demo_banner(self):
        req = make_request('get', '/review/')
        req.session['staged'] = {**REAL, 'rows': [], 'summary': {'ok': 0, 'error': 0}}
        self.assertNotIn('data-upload-demo', steppage.step2_review(req).content.decode())

    def test_demo_rows_have_every_field_the_real_parser_gives(self):
        # ข้อมูลตัวอย่างต้องหน้าตาเหมือนผลของ parse_excel_staged -- ถ้าหน้าจอใช้คีย์ใหม่ จะไม่พังเฉพาะโหมดสาธิต
        src = open(services.excel_import.__file__, encoding='utf-8').read()
        entry = src[src.index('entry = {'):src.index("'status': 'ok', 'message': '',")]
        keys = set(re.findall(r"'([a-z_]+)':", entry))
        for row in steppage._demo_staged()['rows']:
            self.assertLessEqual(keys, set(row))

    def test_demo_url_uses_upload_permission_and_is_not_logged(self):
        self.assertEqual(URL_PERMISSION_MAP['upload_demo'], 'excel_upload')
        self.assertIn('upload_demo', EXCLUDE)
