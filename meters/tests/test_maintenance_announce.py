"""หน้าเว็บประกาศปิดปรับปรุง /admin/announce/ -- ผู้ดูแลระบบหน่วยงาน 5029 เท่านั้น (ไม่แตะ SQL Server)"""
import os
import tempfile

from django.http import HttpResponse, HttpResponseRedirect
from django.test import override_settings

from meters import log_middleware, permission_middleware
from meters.context_processors import cms_environment
from meters.maintenance import announce_file_path, stored_announcement
from meters.permissions import start_view_as, store_access_in_session
from meters.services import activity_log as activity
from meters.views import maintenance_announce

from .helpers import NoDbTestCase
from .test_view_as import ADMIN_GROUPS, ADMIN_ID, FRONT_DESK, STAFF_GROUPS, make_request

URL = '/admin/announce/'
GOOD = {'start': '2099-12-14T08:00', 'end': '2099-12-14T12:00', 'message': 'ย้ายเซิร์ฟเวอร์'}


def announce_request(method='get', groups=ADMIN_GROUPS, dept='5029', data=None):
    req = make_request(URL, method=method, groups=groups, data=data)
    req.session['cms_dept_code'] = dept
    return req


@override_settings(CMS_ADMIN_GROUP_IDS=[ADMIN_ID], CMS_ANNOUNCE_DEPT_CODES=['5029'])
class AnnounceAccessTests(NoDbTestCase):
    def setUp(self):
        self.mw = permission_middleware.CMSMenuPermissionMiddleware(lambda r: HttpResponse())

    def test_only_admin_in_the_department(self):
        self.assertIsNone(self.mw.process_view(announce_request(), None, (), {}))
        for req in (announce_request(dept='5000'), announce_request(dept=''),
                    announce_request(groups=STAFF_GROUPS)):
            self.assertEqual(self.mw.process_view(req, None, (), {}).status_code, 404)

    def test_cannot_save_while_viewing_as(self):
        req = announce_request(method='post', data=GOOD)
        start_view_as(req.session, FRONT_DESK)
        self.assertEqual(self.mw.process_view(req, None, (), {}).status_code, 403)

    def test_other_admin_pages_cannot_save_while_viewing_as(self):
        # เดิมด่านหน้าผู้ดูแลระบบปล่อยผ่านก่อนถึงด่านโหมดจำลอง -- POST สิทธิ์เมนูตามกลุ่มหลุดไปถึง view ได้
        req = make_request('/admin/permissions/', method='post')
        start_view_as(req.session, FRONT_DESK)
        self.assertEqual(self.mw.process_view(req, None, (), {}).status_code, 403)
        stop = make_request('/admin/view-as/stop/', method='post')
        start_view_as(stop.session, FRONT_DESK)
        self.assertIsNone(self.mw.process_view(stop, None, (), {}))

    def test_menu_link_flag(self):
        self.assertTrue(cms_environment(announce_request())['cms_can_announce'])
        self.assertFalse(cms_environment(announce_request(dept='5000'))['cms_can_announce'])

    def test_login_stores_department(self):
        session = announce_request().session
        store_access_in_session(session, {'dept_code': '5029', 'groups': ADMIN_GROUPS})
        self.assertEqual(session['cms_dept_code'], '5029')


@override_settings(CMS_ADMIN_GROUP_IDS=[ADMIN_ID], CMS_ANNOUNCE_DEPT_CODES=['5029'])
class AnnounceViewTests(NoDbTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        override = override_settings(CMS_MAINTENANCE_FLAG_FILE=os.path.join(tmp.name, 'maintenance.json'))
        override.enable()
        self.addCleanup(override.disable)

    def test_empty_page(self):
        body = maintenance_announce(announce_request()).content.decode()
        self.assertIn('ยังไม่มีประกาศ', body)
        self.assertIn('ตั้งประกาศใหม่', body)

    def test_save_shows_preview_and_logs(self):
        req = announce_request('post', data=GOOD)
        resp = maintenance_announce(req)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(stored_announcement()['message'], 'ย้ายเซิร์ฟเวอร์')
        self.assertIn('ตั้งประกาศ วันจันทร์ที่ 14 ธันวาคม 2642', req.activity_result['announce'])

        body = maintenance_announce(announce_request()).content.decode()
        self.assertIn('ตั้งไว้แล้ว', body)
        self.assertIn('แจ้งปิดปรับปรุงระบบ วันจันทร์ที่ 14 ธันวาคม 2642', body)
        self.assertIn('value="2099-12-14T08:00"', body)
        self.assertNotIn('data-announce-dismissible', body)  # ตัวอย่างไม่มีปุ่มปิด
        self.assertIn('อีก <span data-announce-left>1 ชั่วโมง</span> ระบบจะปิดปรับปรุง', body)    # ตัวอย่างแถบช่วงใกล้เวลา (ส้ม)
        self.assertNotIn('data-announce-start', body)  # ตัวอย่างไม่นับถอยหลัง/ไม่เด้งเตือน
        self.assertNotIn('data-announce-warning', body)
        self.assertIn('data-duration-from="announceStart"', body)
        # ยืนยันอีกชั้นก่อนบันทึก: ประกาศขึ้นให้ผู้ใช้ทุกคน
        self.assertIn('data-confirm-title="ประกาศให้ผู้ใช้ทุกคนเห็น?"', body)
        self.assertIn('data-confirm-field="เริ่มปิดปรับปรุง"', body)

    def test_bad_input_keeps_typed_values(self):
        req = announce_request('post', data=dict(GOOD, end='2099-12-14T07:00'))
        body = maintenance_announce(req).content.decode()
        self.assertIn('เวลาสิ้นสุดต้องหลังเวลาเริ่ม', body)
        self.assertIn('value="2099-12-14T07:00"', body)
        self.assertFalse(announce_file_path().exists())
        self.assertFalse(hasattr(req, 'activity_result'))

    def test_clear(self):
        maintenance_announce(announce_request('post', data=GOOD))
        req = announce_request('post', data={'action': 'clear'})
        self.assertEqual(maintenance_announce(req).status_code, 302)
        self.assertIsNone(stored_announcement())
        self.assertIn('ยกเลิกประกาศ', req.activity_result['announce'])

        nothing = announce_request('post', data={'action': 'clear'})
        maintenance_announce(nothing)
        self.assertFalse(hasattr(nothing, 'activity_result'))  # ไม่มีอะไรให้ยกเลิก ไม่ลงประวัติ

    def test_log_builder(self):
        req = announce_request('post')
        req.activity_result = {'announce': 'ตั้งประกาศ X'}
        result = log_middleware._announce_build(req, {}, None, HttpResponseRedirect('/'))
        self.assertEqual(result['action'], activity.ACTION_ANNOUNCE_SAVE)
        self.assertEqual(result['ref_text'], 'ตั้งประกาศ X')
        self.assertIsNone(log_middleware._announce_build(announce_request('post'), {}, None, HttpResponse()))
