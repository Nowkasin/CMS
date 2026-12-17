"""หน้าแก้ไขระบบไฟฟ้า (จัดหน้าใหม่ 2026-12-01) -- SQL Server mock ทั้งหมด"""
import datetime
import json
import importlib
from unittest import mock

from meters import services

from .helpers import NoDbTestCase
from .test_ct import make_request

phase_view = importlib.import_module('meters.views.phase_master')

PHASE = {'Phase_id': 2, 'Phase_type': '3เฟส', 'Phase_desc': 'ระบบไฟฟ้า 3 เฟส', 'UseOrNot': True,
         'UserEntry': 'somchai', 'DateEntry': datetime.datetime(2025, 5, 2, 9, 12),
         'UserUpdate': 'kasint', 'DateUpdate': datetime.datetime(2026, 11, 28, 14, 5)}
ALL = [{'Phase_id': 1, 'Phase_type': '1เฟส', 'Phase_desc': None, 'UseOrNot': True, 'meters_using': 3},
       {'Phase_id': 2, 'Phase_type': '3เฟส', 'Phase_desc': None, 'UseOrNot': True, 'meters_using': 2}]
METERS = [
    {'Meter_id': 7, 'Meter_no': 'E-0042', 'Meter_type_cd': 8, 'UseOrNot': True, 'SubArea_id': 'K5',
     'Ct_flag': True, 'Ct_primary': 800, 'SubArea_name': 'ร้าน 05', 'Contract_code': 'A12/2568'},
    {'Meter_id': 8, 'Meter_no': None, 'Meter_type_cd': 8, 'UseOrNot': False, 'SubArea_id': 'K6',
     'Ct_flag': False, 'Ct_primary': None, 'SubArea_name': None, 'Contract_code': None},
]


class PhaseFormTests(NoDbTestCase):
    def call(self, req, phase_id=2, save=None):
        with mock.patch.object(services, 'fetch_phase_type_by_id', return_value=dict(PHASE)), \
                mock.patch.object(services, 'fetch_phase_types', return_value=ALL), \
                mock.patch.object(services, 'fetch_meters_by_phase_type', return_value=METERS), \
                mock.patch.object(services, 'save_phase_type', **(save or {'return_value': 2})) as saver:
            return phase_view.phase_form(req, phase_id), saver

    def test_edit_page_locks_code_and_shows_impact(self):
        body = self.call(make_request('get', '/phase/2/edit/'))[0].content.decode()
        self.assertIn('id="phaseUnlockBtn"', body)
        self.assertRegex(body, r'name="phase_type" id="phaseTypeInput"[^>]*readonly')
        self.assertIn('ล็อกไว้ เพราะมิเตอร์ 2 ตัวเก็บค่านี้', body)
        self.assertIn('ต่อผ่าน CT 1 ตัว', body)
        self.assertIn('800/5', body)
        self.assertIn('A12/2568', body)
        self.assertIn('data-code="3เฟส"', body)
        # ID / ชื่อช่องเดิมที่ JS และ view ใช้
        for needle in ('id="phaseForm"', 'name="phase_desc"', 'id="useOrNotField"', 'id="openDisableBtn"',
                       'id="confirmModal"', 'id="confirmYes"', 'data-confirm-submit'):
            self.assertIn(needle, body)

    def test_other_codes_exclude_self(self):
        resp, _ = self.call(make_request('get', '/phase/2/edit/'))
        script = resp.content.decode().split('id="phaseOtherCodes"')[1].split('>', 1)[1].split('</script>')[0]
        self.assertEqual(json.loads(script), ['1เฟส'])   # รหัสตัวเองไม่อยู่ในรายการตรวจซ้ำ

    def test_new_page_has_no_lock(self):
        with mock.patch.object(services, 'fetch_phase_types', return_value=ALL):
            body = phase_view.phase_form(make_request('get', '/phase/new/')).content.decode()
        self.assertNotIn('phaseUnlockBtn', body)
        self.assertIn('เพิ่มระบบไฟฟ้าใหม่', body)

    def test_save_error_unlocks_and_keeps_typed_value(self):
        req = make_request('post', '/phase/2/edit/', {'phase_type': '1เฟส', 'phase_desc': 'x', 'use_or_not': 'on'})
        resp, _ = self.call(req, save={'side_effect': ValueError('ระบบไฟฟ้า "1เฟส" มีอยู่แล้ว')})
        body = resp.content.decode()
        self.assertIn('มีอยู่แล้ว', body)
        self.assertNotIn('phaseUnlockBtn', body)
        self.assertIn('value="1เฟส"', body)
        self.assertIn('data-code="3เฟส"', body)     # ค่าเดิมใน DB ไว้เทียบ ไม่ใช่ค่าที่พิมพ์

    def test_save_redirects(self):
        req = make_request('post', '/phase/2/edit/', {'phase_type': '3เฟส', 'phase_desc': 'ใหม่', 'use_or_not': 'on'})
        resp, saver = self.call(req)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(saver.call_args.args[:2], ('3เฟส', 'ใหม่'))
