"""CT ไฟฟ้า / ราคาต่อหน่วย / คิดหน่วยและยอดเงินจากเลขอ่าน -- SQL Server mock ทั้งหมด"""
import importlib
from decimal import Decimal
from unittest import mock

from meters import permissions as permissions_module

from django.contrib.auth.models import User
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.test import RequestFactory, override_settings

from meters import services
from meters.services import billing
from meters.services import ct_master as ct_master_service
from meters.services import meter_import
from meters.services import meters as meter_service

from .helpers import NoDbTestCase, fake_connection

dashboard_view = importlib.import_module('meters.views.dashboard')
invoice_view = importlib.import_module('meters.views.invoice')
meter_view = importlib.import_module('meters.views.meter_master')


def make_request(method, path, data=None, dept='5024'):
    req = getattr(RequestFactory(), method)(path, data or {}, HTTP_HOST='localhost')
    req.user = User(username='bob')
    req.session = SessionStore()
    req.session['cms_dept_code'] = dept   # 5024 กายภาพ (ค่าเริ่มต้น CMS_OWNER_DEPT_CODES)
    return req


class CalculationTests(NoDbTestCase):
    def test_multiplier(self):
        self.assertEqual(billing.ct_multiplier(1, 800), Decimal('160.00'))
        self.assertEqual(billing.ct_multiplier(1, 1600), Decimal('320.00'))
        self.assertEqual(billing.ct_multiplier(0, 800), Decimal('1.00'))
        self.assertEqual(billing.ct_multiplier(1, None), Decimal('1.00'))
        # ตัวคูณที่กรอกชนะอัตราเสมอ (อัตราเก็บไว้อ้างอิง)
        self.assertEqual(billing.ct_multiplier(1, 100, Decimal('80')), Decimal('80.00'))
        self.assertEqual(billing.ct_multiplier(0, None, Decimal('80')), Decimal('80.00'))

    def test_ct_text(self):
        self.assertEqual(billing.ct_text({'Ct_flag': 1, 'Ct_primary': 100, 'Ct_secondary': 1,
                                          'Ct_multiplier': Decimal('100.00')}), '100/1 ×100')
        self.assertEqual(billing.ct_text({'Ct_multiplier': Decimal('80.50')}), '×80.5')
        self.assertEqual(billing.ct_text({'Ct_flag': 0}), '')

    def test_compute_with_and_without_ct(self):
        ct = billing.compute_reading(12450, 12512, Decimal('160'), Decimal('6'))
        self.assertEqual(ct, {'dial_diff': 62, 'loss_units': Decimal('0.00'),
                              'units': Decimal('9920.00'), 'amount': Decimal('59520.00')})
        plain = billing.compute_reading(100, 150, Decimal('1'), Decimal('20'))
        self.assertEqual(plain['units'], Decimal('50.00'))
        self.assertEqual(plain['amount'], Decimal('1000.00'))

    def test_compute_incomplete_or_backwards(self):
        self.assertIsNone(billing.compute_reading(None, 10, 1, 6)['units'])
        backwards = billing.compute_reading(100, 90, 1, 6)
        self.assertEqual(backwards['dial_diff'], -10)
        self.assertIsNone(backwards['units'])
        self.assertIsNone(backwards['amount'])

    def test_default_unit_price(self):
        self.assertEqual(billing.effective_unit_price(9, None), Decimal('20.00'))
        self.assertEqual(billing.effective_unit_price(8, None), Decimal('6.00'))
        self.assertEqual(billing.effective_unit_price(8, Decimal('4.5')), Decimal('4.50'))

    def test_unusual_reason(self):
        self.assertIn('เป็น 0', billing.unusual_reason(Decimal('0'), Decimal('50')))
        self.assertIn('สูงกว่าค่าเฉลี่ย', billing.unusual_reason(Decimal('9920'), Decimal('61')))
        self.assertIsNone(billing.unusual_reason(Decimal('70'), Decimal('61')))
        self.assertIsNone(billing.unusual_reason(Decimal('70'), None))   # ยังไม่มีประวัติ


class ParseSettingsTests(NoDbTestCase):
    def parse(self, type_cd, primary='', secondary='', multiplier='', price='', allowed=None):
        errors = []
        return billing.parse_ct_settings(type_cd, primary, secondary, multiplier, price, errors, allowed=allowed), errors

    def test_water_never_has_ct(self):
        self.assertEqual(self.parse('9', '800', '5', '160', '20'), (((None, None, None), Decimal('20.00')), []))

    def test_multiplier_is_kept_as_typed(self):
        self.assertEqual(self.parse('8', '100', '', '20'), (((100, 5, Decimal('20.00')), None), []))
        # ไม่ตรงกับอัตราก็บันทึกตามที่กรอก, ไม่ระบุอัตราก็ได้, ว่างทั้งหมด = ไม่มี CT
        self.assertEqual(self.parse('8', '100', '1', '80')[0][0], (100, 1, Decimal('80.00')))
        self.assertEqual(self.parse('8', '', '5', '1,000')[0][0], (None, None, Decimal('1000.00')))
        self.assertEqual(self.parse('8'), (((None, None, None), None), []))

    def test_ratio_must_be_in_master(self):
        self.assertEqual(self.parse('8', '800', '5', '160', allowed=[500, 800])[1], [])
        self.assertIn('เพิ่มอัตรานี้ที่เมนูอัตรา CT ก่อน', self.parse('8', '1000', '5', '200', allowed=[500, 800])[1][0])

    def test_invalid_values(self):
        for args, text in (
            (('8', '800', '5', ''), 'ต้องกรอกตัวคูณด้วย'),
            (('8', '5', '1', '5'), 'มากกว่า 5'),
            (('8', 'abc', '5', '5'), 'จำนวนเต็ม'),
            (('8', '100', '0', '5'), 'ตัวหาร'),
            (('8', '100', '800', '5'), 'กรอกสลับกัน'),
            (('8', '', '', 'x'), 'ตัวคูณต้องเป็นตัวเลข'),
            (('8', '', '', 'nan'), 'ตัวคูณต้องเป็นตัวเลข'),
            (('8', '', '', '0'), 'ระหว่าง 1 ถึง'),
            (('8', '', '', '1.234'), 'ตัวคูณมีทศนิยม'),
            (('8', '', '', '', '-1'), 'ไม่ติดลบ'),
            (('8', '', '', '', '1.234'), 'ไม่เกิน 2 ตำแหน่ง'),
            (('8', '', '', '', 'x'), 'ต้องเป็นตัวเลข'),
        ):
            with self.subTest(args=args):
                _, errors = self.parse(*args)
                self.assertTrue(any(text in e for e in errors), errors)


class ElectricMeterNoTests(NoDbTestCase):
    def save(self, type_cd, meter_no, meter_id=None):
        _, cursor = fake_connection(lambda sql, params: (12,) if 'sp_getapplock' in sql else (9, None))
        meter_import.sp_meter_save(cursor, 'L', 'A', 'S', type_cd, meter_no, 'รอ Gen เลข', 'bob', [], meter_id=meter_id)
        sql, params = cursor.executed[-1]
        self.assertIn('sp_Contract_Meter_Save', sql)
        return params[5], params[6]

    def test_new_electric_meter_without_number_gets_next_one(self):
        self.assertEqual(self.save(8, None), ('E012', 'ปกติ'))

    def test_other_cases_are_untouched(self):
        self.assertEqual(self.save(8, 'X1')[0], 'X1')
        self.assertIsNone(self.save(9, None)[0])               # น้ำ: SP สร้าง W001 เอง
        self.assertIsNone(self.save(8, None, meter_id=5)[0])   # แก้ไขมิเตอร์เดิมไม่สร้างเลข


class ApplyBillingTests(NoDbTestCase):
    def test_updates_reading_from_meter_ct(self):
        def handler(sql, params):
            if 'SELECT rd.Reading_before' in sql:
                return (12450, 12512, None, 8, True, 100, None, None, None, Decimal('160'))
            return None
        _, cursor = fake_connection(handler)
        result = billing.apply_reading_billing(cursor, 77)
        self.assertEqual(result['units'], Decimal('9920.00'))
        sql, params = cursor.executed[1]
        self.assertIn('UPDATE dbo.Contract_meter_reading_tr', sql)
        self.assertIn('Contract_fi_doc IS NULL', sql)
        # Owner_unit ว่าง = กายภาพ -> DR
        self.assertEqual(params, (62, Decimal('160.00'), Decimal('9920.00'), Decimal('6.00'),
                                  Decimal('59520.00'), Decimal('0.00'), Decimal('0.00'), 'DR', 77))
        self.assertEqual(result['doc_type'], 'DR')

    def test_posted_row_is_not_recalculated(self):
        _, cursor = fake_connection(lambda sql, params: (1, 2, '2100000001', 8, True, 800, None, Decimal('2'), 'SUS', None))
        self.assertIsNone(billing.apply_reading_billing(cursor, 77))
        self.assertEqual(len(cursor.executed), 1)

    def test_save_meter_reading_applies_billing_in_same_transaction(self):
        def handler(sql, params):
            if 'sp_Contract_Meter_Reading_Save' in sql:
                return (77,)
            if 'SELECT rd.Reading_before' in sql:
                return (100, 150, None, 9, False, None, None, None, None, None)
            return None
        conn, cursor = fake_connection(handler)
        with mock.patch.object(meter_service, 'get_db_connection', return_value=conn):
            meter_service.save_meter_reading(1, 2569, 11, 100, 150, 'bob')
        self.assertTrue(any('UPDATE dbo.Contract_meter_reading_tr' in sql for sql, _ in cursor.executed))
        conn.commit.assert_called_once()

    def _subarea_handler(self, fail_reading=False):
        def handler(sql, params):
            if 'sp_Contract_Meter_Save' in sql:
                return (9,)
            if 'sp_Contract_Meter_Reading_Save' in sql:
                if fail_reading:
                    raise RuntimeError('db')
                return (77,)
            if 'SELECT rd.Reading_before' in sql:
                return (100, 150, None, 8, False, None, None, Decimal('2'), 'SUS', None)
            return None
        return handler

    def save_subarea(self, conn, **kw):
        with mock.patch.object(meter_service, 'get_db_connection', return_value=conn):
            return meter_service.save_subarea_meters(
                'L1', 'A1', 'S1', 'bob', False, None, None, True, None, 'E9', None,
                readings=[('electric', 100, 150)], billing_year_be=2569, billing_month=11,
                contract_id=7, contract_code='C/1', **kw)

    def test_new_subarea_meter_gets_owner_and_reading_in_one_commit(self):
        # เดิมมิเตอร์ใหม่จากแดชบอร์ดไม่มีหน่วยงาน (นับเป็นกายภาพ) และเลขอ่าน commit แยกทีหลัง
        conn, cursor = fake_connection(self._subarea_handler())
        self.save_subarea(conn, owner_unit='SUS')
        owner = [p for sql, p in cursor.executed if 'SET Owner_unit' in sql]
        self.assertEqual(owner, [('SUS', Decimal('0.00'), 9)])
        self.assertTrue(any('UPDATE dbo.Contract_meter_reading_tr' in sql for sql, _ in cursor.executed))
        conn.commit.assert_called_once()

    def test_failed_reading_saves_nothing(self):
        conn, _ = fake_connection(self._subarea_handler(fail_reading=True))
        with self.assertRaises(RuntimeError):
            self.save_subarea(conn, owner_unit='SUS')
        conn.commit.assert_not_called()

    def test_existing_meter_owner_untouched(self):
        conn, cursor = fake_connection(self._subarea_handler())
        with mock.patch.object(meter_service, 'get_db_connection', return_value=conn):
            meter_service.save_subarea_meters('L1', 'A1', 'S1', 'bob', False, None, None, True, 9, 'E9', None,
                                              owner_unit='SUS')
        self.assertFalse(any('SET Owner_unit' in sql for sql, _ in cursor.executed))

    def test_latest_amounts_by_subarea(self):
        conn, _ = fake_connection()
        conn.cursor.return_value.fetchall = lambda: [('S1 ', 256911, Decimal('260'), None, 1, 1, 10, 23, 2, 5, 9)]
        with mock.patch.object(meter_service, 'get_db_connection', return_value=conn):
            result = meter_service.fetch_latest_amounts(['S1'])
        self.assertEqual(result, {'S1': {'year': 2569, 'month': 11, 'water': Decimal('260'), 'electric': None,
                                         'unbilled': 1, 'water_reading': (10, 23),
                                         'electric_reading': None}})      # ไฟ 2 เครื่อง ไม่รวมเลขข้ามเครื่อง
        self.assertEqual(meter_service.fetch_latest_amounts([]), {})

    def test_standalone_meter_saves_ct_settings(self):
        def handler(sql, params):
            if 'Contract_location_subarea_ms' in sql:
                return ('L1', 'A1')
            if 'sp_Contract_Meter_Save' in sql:
                return (5,)
            return None
        conn, cursor = fake_connection(handler)
        with mock.patch.object(meter_service, 'get_db_connection', return_value=conn):
            meter_service.save_standalone_meter('S1', 8, 'E1', None, 'bob', meter_id=5,
                                                billing=((800, 5, Decimal('160.00')), Decimal('6.00')))
        sql, params = cursor.executed[-1]
        self.assertIn('SET Ct_flag = ?, Ct_primary = ?, Ct_secondary = ?, Ct_multiplier = ?, Unit_price = ?', sql)
        self.assertEqual(params, (1, 800, 5, Decimal('160.00'), Decimal('6.00'), 'bob', 5))


class LossTests(NoDbTestCase):
    """ค่าสูญเสียของส่วนพัฒนาความยั่งยืน -- ตัวอย่างจากไฟล์ "การคิดหน่วยที่ใช้ไป.xlsx" ชีตแรก"""

    def test_examples_from_sustainability_sheet(self):
        # บริษัท ไทยอิงเกอร์: 1290-1176 = 114, สูญเสีย 2.28, CT 250/5 = 50, 10 บาท
        r = billing.compute_reading(1176, 1290, billing.ct_multiplier(1, 250), Decimal('10'), Decimal('2'))
        self.assertEqual((r['loss_units'], r['units'], r['amount']),
                         (Decimal('2.28'), Decimal('5814.00'), Decimal('58140.00')))
        # วิมลจันทร์: ไม่มี CT แต่ยังคิด 2%
        r = billing.compute_reading(1508, 1646, Decimal('1'), Decimal('6'), Decimal('2'))
        self.assertEqual((r['units'], r['amount']), (Decimal('140.76'), Decimal('844.56')))

    def test_physical_unit_unchanged(self):
        r = billing.compute_reading(18368, 18450, Decimal('1'), Decimal('6'), Decimal('0'))
        self.assertEqual((r['units'], r['amount']), (Decimal('82.00'), Decimal('492.00')))

    def test_parse_defaults_by_owner(self):
        errors = []
        self.assertEqual(billing.parse_loss_settings(8, 'SUS', '', errors), ('SUS', Decimal('0.00')))
        self.assertEqual(billing.parse_loss_settings(8, 'PHY', '', errors), ('PHY', Decimal('0.00')))
        self.assertEqual(billing.parse_loss_settings(8, '', '', errors), ('PHY', Decimal('0.00')))
        self.assertEqual(billing.parse_loss_settings(8, 'SUS', '1.5', errors), ('SUS', Decimal('1.50')))
        # มิเตอร์น้ำไม่คิดค่าสูญเสียเสมอ แม้ส่งค่ามา
        self.assertEqual(billing.parse_loss_settings(9, 'SUS', '5', errors), ('SUS', Decimal('0.00')))
        self.assertEqual(errors, [])

    def test_parse_rejects_bad_values(self):
        for raw in ('abc', '-1', '0.005', '25'):
            errors = []
            billing.parse_loss_settings(8, 'SUS', raw, errors)
            self.assertEqual(len(errors), 1, raw)
        errors = []
        billing.parse_loss_settings(8, 'XYZ', '', errors)
        self.assertIn('หน่วยงาน', errors[0])

    def test_apply_snapshots_loss(self):
        def handler(sql, params):
            if 'SELECT rd.Reading_before' in sql:
                return (1176, 1290, None, 8, True, 250, Decimal('10'), Decimal('2'), 'SUS', None)
            return None
        _, cursor = fake_connection(handler)
        result = billing.apply_reading_billing(cursor, 9)
        self.assertEqual(result['units'], Decimal('5814.00'))
        sql, params = cursor.executed[1]
        self.assertIn('Loss_pct = ?, Loss_units = ?, Document_type = ?', sql)
        self.assertEqual(params[-4:], (Decimal('2.00'), Decimal('2.28'), '61', 9))

    def test_water_meter_never_gets_loss(self):
        self.assertEqual(billing.effective_loss_pct(9, Decimal('2')), Decimal('0.00'))
        info = billing.meter_billing_info({'Meter_type_cd': 9, 'Owner_unit': 'SUS', 'Loss_pct': Decimal('2')})
        self.assertEqual(info['loss_pct'], Decimal('0.00'))
        self.assertEqual(info['owner_label'], 'ส่วนพัฒนาความยั่งยืน')

    def test_doc_type(self):
        self.assertEqual(billing.doc_type_of('SUS'), '61')
        self.assertEqual(billing.doc_type_of(None), 'DR')
        self.assertEqual(billing.doc_type_of('PHY'), 'DR')

    def test_standalone_meter_saves_owner_and_loss(self):
        def handler(sql, params):
            if 'Contract_location_subarea_ms' in sql:
                return ('L1', 'A1')
            if 'sp_Contract_Meter_Save' in sql:
                return (5,)
            return None
        conn, cursor = fake_connection(handler)
        with mock.patch.object(meter_service, 'get_db_connection', return_value=conn):
            meter_service.save_standalone_meter('S1', 8, 'E1', None, 'bob', meter_id=5,
                                                billing=((None, None, None), None), loss=('SUS', Decimal('2.00')))
        sql, params = cursor.executed[-1]
        self.assertIn('SET Owner_unit = ?, Loss_pct = ?', sql)
        self.assertEqual(params, ('SUS', Decimal('2.00'), 5))


@override_settings(CMS_OWNER_DEPT_CODES={'PHY': ['5024', 'BOTH'], 'SUS': ['5025', 'BOTH']})
class MeterFormTests(NoDbTestCase):
    METER = {'Meter_id': 5, 'Location_id': 'L1', 'Area_id': 'A1', 'SubArea_id': 'S1', 'Meter_type_cd': 8,
             'Meter_no': 'E1', 'Meter_no_status': 'ปกติ', 'Phase_type': None, 'Meter_remark': None,
             'UseOrNot': True, 'Ct_flag': True, 'Ct_primary': 800, 'Unit_price': None, 'SubArea_name': 'n'}

    AREA = {'contract_code': 'C-77', 'contract_no': 77, 'customer_name': 'ผู้เช่าทดสอบ', 'Area_name': 'a'}
    HISTORY = {5: {'last_after': 18450, 'last_period': (10, 2569), 'avg_units': None}}

    def setUp(self):
        # ตัวเลือกอัตรา CT มาจาก master (deploy/2026-12-ct-master) -- ทุกเทสต์ในคลาสนี้ไม่ต่อฐานข้อมูล
        patcher = mock.patch.object(ct_master_service, 'fetch_ct_ratios',
                                    return_value=[{'Ct_primary': p} for p in (500, 600, 800, 1600)])
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, req, save=None, area=None):
        # area เป็น Exception = จำลองฐานข้อมูลล้มตอนดึงข้อมูลแผงขวา
        area_kw = {'side_effect': area} if isinstance(area, Exception) else {'return_value': area or self.AREA}
        with mock.patch.object(services, 'fetch_meter_by_id', return_value=dict(self.METER)), \
                mock.patch.object(services, 'fetch_subarea_options', return_value=[]), \
                mock.patch.object(services, 'fetch_phase_options', return_value=[]), \
                mock.patch.object(services, 'fetch_subarea_meters', **area_kw), \
                mock.patch.object(services, 'fetch_reading_history', return_value=self.HISTORY), \
                mock.patch.object(services, 'save_standalone_meter', return_value=5) as saver:
            resp = meter_view.meter_form(req, 5)
        return resp, saver

    def test_edit_header_side_panel_and_locked_subarea(self):
        req = make_request('get', '/meters/5/edit/')
        req.session['cms_permissions'] = {'meter_management': True, 'dashboard_view': True}
        body = self.call(req)[0].content.decode()
        self.assertIn('<span class="sr-only">แก้ไขมิเตอร์</span>', body)
        self.assertIn('>E1</span>', body)                       # หัวหน้าเป็นเลขเครื่อง ไม่ใช่ Meter_id
        self.assertIn('C-77', body)
        self.assertIn('ผู้เช่าทดสอบ', body)
        self.assertIn('>18450</span>', body)
        self.assertIn('รอบ ตุลาคม 2569', body)
        self.assertIn('href="/dashboard/edit/S1/"', body)
        self.assertIn('id="subareaMoveBtn"', body)
        self.assertIn('<div id="subareaPicker" class="hidden">', body)
        self.assertIn('id="openDisableBtn"', body)
        self.assertIn('id="meterDirty"', body)

    # ----- ปิดมิเตอร์ที่ยังไม่มีเลขอ่านรอบนี้ (ยอดช่วงสุดท้ายจะไม่ถูกตั้งหนี้) -----
    DISABLE_POST = {'subarea_id': 'S1', 'meter_no': 'E1', 'use_or_not': '',
                    'owner_unit': 'PHY', 'loss_pct': ''}

    def _current_history(self, after=18450):
        import datetime
        from meters.utils import current_year_be
        return {5: {'last_after': after, 'last_period': (datetime.date.today().month, current_year_be()),
                    'avg_units': None}}

    def test_disable_without_current_reading_needs_confirm(self):
        req = make_request('post', '/meters/5/edit/', dict(self.DISABLE_POST), dept='BOTH')
        resp, saver = self.call(req)
        saver.assert_not_called()
        body = resp.content.decode()
        self.assertIn('ยังไม่ได้บันทึกเลขอ่านรอบ', body)
        self.assertIn('id="confirmNoFinalReading"', body)

    def test_disable_with_confirm_saves(self):
        req = make_request('post', '/meters/5/edit/',
                           dict(self.DISABLE_POST, confirm_no_final_reading='1'), dept='BOTH')
        resp, saver = self.call(req)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(saver.call_args.kwargs['use_or_not'], 0)

    def test_disable_with_current_reading_needs_no_confirm(self):
        self.HISTORY = self._current_history()
        resp, saver = self.call(make_request('post', '/meters/5/edit/', dict(self.DISABLE_POST), dept='BOTH'))
        self.assertEqual(resp.status_code, 302)
        # เลขรอบนี้มีแต่เลขก่อน (ยังไม่จดเลขหลัง) = ยังถือว่าไม่มีเลขสุดท้าย
        self.HISTORY = self._current_history(after=None)
        resp, saver = self.call(make_request('post', '/meters/5/edit/', dict(self.DISABLE_POST), dept='BOTH'))
        saver.assert_not_called()

    def test_disable_not_blocked_when_history_fails(self):
        resp, saver = self.call(make_request('post', '/meters/5/edit/', dict(self.DISABLE_POST), dept='BOTH'),
                                area=RuntimeError('db'))
        self.assertEqual(resp.status_code, 302)

    def test_save_while_active_is_not_warned(self):
        req = make_request('post', '/meters/5/edit/', dict(self.DISABLE_POST, use_or_not='on'), dept='BOTH')
        self.assertEqual(self.call(req)[0].status_code, 302)

    def test_post_sustain_without_loss_gets_zero(self):
        req = make_request('post', '/meters/5/edit/', {
            'subarea_id': 'S1', 'meter_no': 'E1', 'use_or_not': 'on',
            'owner_unit': 'SUS', 'loss_pct': ''}, dept='BOTH')
        resp, saver = self.call(req)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(saver.call_args.kwargs['loss'], ('SUS', Decimal('0.00')))

    def test_edit_form_shows_owner_and_loss(self):
        meter = dict(self.METER, Owner_unit='SUS', Loss_pct=Decimal('1.5'))
        with mock.patch.object(services, 'fetch_meter_by_id', return_value=meter), \
                mock.patch.object(services, 'fetch_subarea_options', return_value=[]), \
                mock.patch.object(services, 'fetch_phase_options', return_value=[]), \
                mock.patch.object(services, 'fetch_subarea_meters', return_value=self.AREA), \
                mock.patch.object(services, 'fetch_reading_history', return_value=self.HISTORY):
            body = meter_view.meter_form(make_request('get', '/meters/5/edit/', dept='5025'), 5).content.decode()
        # ผู้ใช้ยั่งยืนหน่วยงานเดียว: เห็นหน่วยงานเป็นข้อความ ไม่มีปุ่มสลับ
        self.assertIn('data-owner-fixed', body)
        self.assertIn('<input type="hidden" name="owner_unit" value="SUS">', body)
        self.assertNotIn('type="radio" name="owner_unit"', body)
        self.assertIn('value="1.50"', body)
        self.assertIn('id="lossField"', body)
        # ส่วนการคิดเงินแสดงทุกช่องไว้เสมอ ไม่พับ
        self.assertIn('<div id="billingFields">', body)
        self.assertNotIn('billingEditBtn', body)
        self.assertNotIn('Document Type', body)


    def test_bad_loss_blocks_save(self):
        req = make_request('post', '/meters/5/edit/', {
            'subarea_id': 'S1', 'meter_no': 'E1', 'use_or_not': 'on',
            'owner_unit': 'SUS', 'loss_pct': '0.02x'}, dept='BOTH')
        resp, saver = self.call(req)
        self.assertEqual(resp.status_code, 200)
        saver.assert_not_called()
        self.assertIn('ค่าสูญเสียต้องเป็นตัวเลข', resp.content.decode())

    # ----- แบ่งสิทธิ์การคิดเงินตามหน่วยงาน (ผู้ใช้สั่ง 2026-12-14: 5024 กายภาพ / 5025 ยั่งยืน) -----
    POST_BILLING = {'subarea_id': 'S1', 'meter_no': 'E1', 'use_or_not': 'on', 'ct_multiplier': '320',
                    'ct_primary': '1600', 'owner_unit': 'PHY', 'loss_pct': ''}

    def test_other_unit_meter_is_not_found(self):
        # มิเตอร์ของกายภาพ (Owner_unit ว่าง = PHY) เปิดโดยคนยั่งยืน/ไม่มีหน่วยงาน = 404 และไม่บันทึก
        from django.http import Http404
        for dept in ('5025', '', '9999'):
            with self.subTest(dept=dept), self.assertRaises(Http404):
                self.call(make_request('post', '/meters/5/edit/', self.POST_BILLING, dept=dept))

    def test_new_meter_without_unit_locks_billing(self):
        with mock.patch.object(services, 'fetch_subarea_options', return_value=[]),                 mock.patch.object(services, 'fetch_phase_options', return_value=[]):
            body = meter_view.meter_form(make_request('get', '/meters/new/', dept='9999')).content.decode()
        self.assertIn('data-billing-locked', body)
        self.assertIn('disabled:opacity-60" disabled>', body)

    def test_own_unit_can_edit_billing(self):
        # ยั่งยืนตั้ง CT ได้
        req = make_request('post', '/meters/5/edit/', dict(self.POST_BILLING, owner_unit='SUS'), dept='5025')
        with mock.patch.object(services, 'fetch_meter_by_id', return_value=dict(self.METER, Owner_unit='SUS')),                 mock.patch.object(services, 'save_standalone_meter', return_value=5) as saver:
            resp = meter_view.meter_form(req, 5)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(saver.call_args.kwargs['billing'][0], (1600, 5, Decimal('320.00')))

    def test_physical_meter_never_has_ct(self):
        # มิเตอร์กายภาพไม่มี CT (ผู้ใช้สั่ง 2026-12-14) -- ส่ง CT มาก็บันทึกเป็นไม่มี CT
        resp, saver = self.call(make_request('post', '/meters/5/edit/', self.POST_BILLING, dept='5024'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(saver.call_args.kwargs['billing'][0], (None, None, None))
        body = self.call(make_request('get', '/meters/5/edit/', dept='5024'))[0].content.decode()
        self.assertIn('id="ctField" class="border-t border-gray-100 hidden"', body)
        # แทนช่อง CT ด้วยข้อความว่าตั้งใจไม่มี CT
        self.assertIn('id="ctPhysicalNote" class="grid grid-cols-1 gap-2 border-t border-gray-100 py-4 sm:grid-cols-[160px_minmax(0,1fr)] sm:items-center sm:gap-4 "', body)
        self.assertIn('มิเตอร์ของส่วนพัฒนากายภาพไม่ใช้ CT', body)
        body = self.call(make_request('get', '/meters/5/edit/', dept='5024'))[0].content.decode()
        self.assertNotIn('data-billing-locked', body)
        self.assertIn('<input type="hidden" name="owner_unit" value="PHY">', body)   # ย้ายไปอีกหน่วยงานไม่ได้

    def test_cannot_move_meter_to_other_unit(self):
        resp, saver = self.call(make_request('post', '/meters/5/edit/', dict(self.POST_BILLING, owner_unit='SUS')))
        self.assertEqual(resp.status_code, 200)
        saver.assert_not_called()
        self.assertIn('เลือกหน่วยงานได้เฉพาะหน่วยงานของคุณ', resp.content.decode())

    def test_admin_edits_every_unit(self):
        from meters import permissions
        meter = dict(self.METER, Owner_unit='SUS')
        req = make_request('post', '/meters/5/edit/', dict(self.POST_BILLING, owner_unit='PHY'), dept='')
        with mock.patch.object(permissions, 'is_cms_admin', return_value=True),                 mock.patch.object(services, 'fetch_meter_by_id', return_value=meter),                 mock.patch.object(services, 'save_standalone_meter', return_value=5) as saver:
            resp = meter_view.meter_form(req, 5)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(saver.call_args.kwargs['loss'][0], 'PHY')

    def test_admin_sees_owner_toggle(self):
        with mock.patch.object(permissions_module, 'is_cms_admin', return_value=True):
            body = self.call(make_request('get', '/meters/5/edit/', dept=''))[0].content.decode()
        self.assertIn('type="radio" name="owner_unit" value="SUS"', body)
        self.assertNotIn('data-owner-fixed', body)

    def test_reading_link_needs_dashboard_permission(self):
        body = self.call(make_request('get', '/meters/5/edit/'))[0].content.decode()
        self.assertNotIn('บันทึกเลขอ่านของพื้นที่นี้', body)

    def test_side_panel_failure_still_renders_form(self):
        resp = self.call(make_request('get', '/meters/5/edit/'), area=RuntimeError('db'))[0]
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode()
        self.assertIn('id="meterNoInput"', body)
        self.assertNotIn('เลขอ่านล่าสุด', body)

    def test_failed_post_with_other_subarea_opens_picker(self):
        req = make_request('post', '/meters/5/edit/', {
            'subarea_id': 'S2', 'meter_no': '', 'use_or_not': 'on'})
        resp, saver = self.call(req)
        saver.assert_not_called()
        body = resp.content.decode()
        self.assertIn('<div id="subareaPicker" class="">', body)
        self.assertIn('id="subareaLocked" class="flex items-center gap-2 hidden"', body)

    def test_add_form_has_type_select_and_no_side_panel(self):
        with mock.patch.object(services, 'fetch_subarea_options', return_value=[]), \
                mock.patch.object(services, 'fetch_phase_options', return_value=[]):
            body = meter_view.meter_form(make_request('get', '/meters/new/'), None).content.decode()
        self.assertIn('id="meterTypeSelect"', body)
        self.assertNotIn('id="subareaMoveBtn"', body)
        self.assertNotIn('เลขอ่านล่าสุด', body)
        self.assertNotIn('id="meterDirty"', body)

    def test_edit_form_shows_current_ct(self):
        body = self.call(make_request('get', '/meters/5/edit/'))[0].content.decode()
        self.assertIn('<option value="800" selected>800</option>', body)
        # มิเตอร์เดิมที่ยังไม่มี Ct_multiplier แสดงตัวคูณที่ใช้คิดอยู่ (800/5)
        self.assertRegex(body, r'id="ctMultiplierInput" autocomplete="off"\s+value="160"')
        self.assertRegex(body, r'id="ctSecondaryInput" autocomplete="off"\s+value="5"')
        self.assertIn('ตัวคูณ ×160', body)

    def test_post_passes_billing_to_service(self):
        req = make_request('post', '/meters/5/edit/', {
            'subarea_id': 'S1', 'meter_no': 'E1', 'use_or_not': 'on',
            'ct_primary': '1600', 'ct_secondary': '5', 'ct_multiplier': '80', 'unit_price': '5.50', 'owner_unit': 'SUS'}, dept='BOTH')
        resp, saver = self.call(req)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(saver.call_args.kwargs['billing'], ((1600, 5, Decimal('80.00')), Decimal('5.50')))

    def test_ratio_outside_master_is_rejected(self):
        # ฟอร์มไม่มีช่องพิมพ์เองแล้ว -- ค่าที่ดัดแปลงส่งมาเองต้องไม่ผ่าน
        req = make_request('post', '/meters/5/edit/', {
            'subarea_id': 'S1', 'meter_no': 'E1', 'use_or_not': 'on',
            'ct_primary': '1000', 'ct_multiplier': '200', 'owner_unit': 'SUS'}, dept='BOTH')
        resp, saver = self.call(req)
        saver.assert_not_called()
        body = resp.content.decode()
        self.assertIn('เพิ่มอัตรานี้ที่เมนูอัตรา CT ก่อน', body)
        self.assertNotIn('ct_primary_other', body)
        self.assertNotIn('อื่น ๆ (ระบุเอง)', body)


class EditMeterReadingTests(NoDbTestCase):
    SUBAREA = {
        'Location_id': 'L1', 'Area_id': 'A1', 'SubArea_id': 'S1', 'SubArea_name': 'n',
        'Area_name': 'a', 'Location_name': 'l', 'contract_code': None, 'contract_no': None,
        'customer_id': None, 'customer_name': None, 'water': None,
        'electric': {'Meter_id': 2, 'Meter_type_cd': 8, 'Meter_no': 'E1', 'Phase_type': None,
                     'Ct_flag': True, 'Ct_primary': 800, 'Unit_price': None},
    }
    HISTORY = {2: {'last_after': 12450, 'last_period': (10, 2569), 'units': [], 'avg_units': Decimal('61')}}

    def call(self, req):
        with mock.patch.object(services, 'fetch_subarea_meters', return_value=self.SUBAREA), \
                mock.patch.object(services, 'fetch_reading_periods', return_value=[(2569, 5), (2569, 11)]), \
                mock.patch.object(services, 'fetch_period_contracts', return_value=[]), \
                mock.patch.object(services, 'fetch_readings_for_meters', return_value={}), \
                mock.patch.object(services, 'fetch_reading_history', return_value=self.HISTORY), \
                mock.patch.object(services, 'fetch_phase_options', return_value=[]), \
                mock.patch.object(services, 'save_subarea_meters',
                                  return_value=([], {'water': None, 'electric': 2})) as save_meters, \
                mock.patch.object(services, 'save_meter_reading', return_value=77) as save_reading:
            resp = dashboard_view.edit_meter(req, 'S1')
        return resp, save_meters, save_reading

    def post(self, **extra):
        data = {'electric_enable': 'on', 'electric_meter_no': 'E1',
                'electric_reading_before': '12450', 'electric_reading_after': '12512',
                'billing_year': '2569', 'billing_month': '11'}
        data.update(extra)
        return make_request('post', '/dashboard/edit/S1/', data)

    def test_get_prefills_previous_reading_and_shows_ct(self):
        body = self.call(make_request('get', '/dashboard/edit/S1/?year=2569&month=11'))[0].content.decode()
        self.assertIn('value="12450" data-reading-before', body)
        self.assertIn('readonly', body)
        self.assertIn('ดึงจากเลขหลังรอบ ตุลาคม 2569', body)
        self.assertIn('CT 800/5 ×160', body)
        self.assertIn('data-multiplier="160.00"', body)

    def test_reading_with_letters_is_rejected_and_not_saved(self):
        # หน้าเว็บกรองให้เหลือแต่ตัวเลขแล้ว (edit_meter.js) แต่ server ต้องปฏิเสธเองด้วย เผื่อ JavaScript ไม่ทำงาน
        for bad in ('12a12', '12,5x', '1.5'):
            with self.subTest(bad=bad):
                resp, _save_meters, save_reading = self.call(self.post(electric_reading_after=bad))
                self.assertEqual(resp.status_code, 200)
                save_reading.assert_not_called()
                self.assertIn('เลขอ่านหลัง (ไฟ)', resp.content.decode())

    def test_reading_inputs_ask_for_numeric_keyboard(self):
        body = self.call(make_request('get', '/dashboard/edit/S1/?year=2569&month=11'))[0].content.decode()
        self.assertIn('inputmode="numeric" pattern="[0-9]*" autocomplete="off"\n             id="electricReadingAfter"', body)

    def test_get_layout_keeps_form_contract(self):
        body = self.call(make_request('get', '/dashboard/edit/S1/?year=2569&month=11'))[0].content.decode()
        # รอบบิล: ฟอร์ม GET + เดือนที่มีเลขเป็นลิงก์ เดือนที่เลือกมี aria-current
        self.assertIn('<form method="get"', body)
        self.assertIn('href="?year=2569&amp;month=5"', body)
        self.assertEqual(body.count('aria-current="page"'), 1)
        self.assertIn('รอบบิล พฤศจิกายน 2569', body)
        self.assertIn('รอบนี้ยังไม่มีเลขอ่าน', body)
        self.assertIn('ดึงจากเลขหลังรอบ ตุลาคม 2569', body)     # บอกครั้งเดียวใต้ช่องเลขก่อน
        self.assertNotIn('เลขก่อนดึงจากเลขหลังรอบ', body)
        # ชื่อช่อง/ID ที่ view, edit_meter.js และ tour.js ใช้
        for needle in ('id="waterEnable"', 'id="electricEnable"', 'id="waterFields"', 'id="electricFields"',
                       'name="water_enable"', 'name="electric_enable"', 'name="electric_meter_no"',
                       'name="electric_phase"', 'name="electric_reading_after"', 'name="billing_month"',
                       'data-unlock-before="electricReadingBefore"', 'id="meterTotals"',
                       'data-confirm-field="เลขมิเตอร์ไฟฟ้า"'):
            self.assertIn(needle, body)
        # มิเตอร์ไฟมีเลขแล้ว -> ข้อมูลเครื่องพับไว้ ส่วนน้ำยังไม่มีมิเตอร์ -> เปิดไว้
        self.assertEqual(body.count('<details class="group border-t border-gray-100" open>'), 1)

    def test_only_months_with_readings_are_listed_and_latest_opens_first(self):
        body = self.call(make_request('get', '/dashboard/edit/S1/'))[0].content.decode()
        self.assertIn('รอบบิล พฤศจิกายน 2569', body)       # ไม่ระบุรอบ = รอบล่าสุดที่มีเลข
        self.assertIn('title="พฤษภาคม 2569"', body)
        self.assertNotIn('title="มิถุนายน 2569"', body)    # เดือนที่ไม่มีเลขไม่แสดง
        # ปุ่มลัดเสนอเดือนถัดจากรอบล่าสุด และเปิดเดือนว่างได้
        self.assertIn('กรอกรอบ ธันวาคม 2569', body)
        self.assertIn('<option value="12" selected>ธันวาคม</option>', body)
        body = self.call(make_request('get', '/dashboard/edit/S1/?year=2569&month=12'))[0].content.decode()
        self.assertIn('รอบบิล ธันวาคม 2569', body)
        self.assertNotIn('title="ธันวาคม 2569"', body)
        self.assertIn('aria-label="ธันวาคม 2569 ยังไม่มีเลขอ่าน"', body)    # เดือนที่เปิดอยู่เห็นในแถบ
        self.assertNotIn('กรอกรอบ ธันวาคม 2569', body)                     # เปิดอยู่แล้ว ไม่ต้องมีปุ่มลัด

    def test_next_new_period_rolls_over_to_january(self):
        with mock.patch.object(services, 'fetch_readings_for_meters', return_value={}), \
                mock.patch.object(services, 'fetch_reading_history', return_value={}), \
                mock.patch.object(services, 'fetch_phase_options', return_value=[]):
            ctx = dashboard_view._edit_meter_context(self.SUBAREA, 2569, 12, [], periods=[(2568, 3), (2569, 12)])
        self.assertEqual((ctx['new_year'], ctx['new_month']), (2570, 1))
        self.assertEqual([y for y, _months in ctx['saved_years']], [2569, 2568])

    def test_period_already_saved_note(self):
        with mock.patch.object(services, 'fetch_subarea_meters', return_value=self.SUBAREA), \
                mock.patch.object(services, 'fetch_reading_periods', return_value=[(2569, 5), (2569, 11)]), \
                mock.patch.object(services, 'fetch_period_contracts', return_value=[]), \
                mock.patch.object(services, 'fetch_readings_for_meters',
                                  return_value={2: {'Reading_before': 12450, 'Reading_after': 12500,
                                                    'Contract_id': 9, 'Contract_code': 'C-9'}}), \
                mock.patch.object(services, 'fetch_reading_history', return_value=self.HISTORY), \
                mock.patch.object(services, 'fetch_phase_options', return_value=[]):
            body = dashboard_view.edit_meter(
                make_request('get', '/dashboard/edit/S1/?year=2569&month=11'), 'S1').content.decode()
        self.assertIn('รอบนี้บันทึกเลขอ่านไว้แล้ว', body)
        self.assertIn('เลขอ่านรอบนี้บันทึกใต้สัญญา C-9', body)
        self.assertNotIn('แก้เลขก่อน</button>', body)

    def test_unusual_units_need_confirmation_and_keep_values(self):
        resp, save_meters, save_reading = self.call(self.post())
        self.assertEqual(resp.status_code, 200)
        save_meters.assert_not_called()
        save_reading.assert_not_called()
        body = resp.content.decode()
        self.assertIn('หน่วยที่ใช้ดูผิดปกติ', body)
        self.assertIn('name="confirm_unusual"', body)
        self.assertIn('value="12512"', body)

    def test_confirmed_unusual_units_are_saved(self):
        resp, save_meters, save_reading = self.call(self.post(confirm_unusual='1'))
        self.assertEqual(resp.status_code, 302)
        save_reading.assert_not_called()   # เลขอ่านบันทึกใน transaction เดียวกับทะเบียนมิเตอร์แล้ว
        self.assertEqual(save_meters.call_args.kwargs['owner_unit'], 'PHY')   # ผู้ใช้ dept 5024
        kwargs = save_meters.call_args.kwargs
        self.assertEqual(kwargs['readings'], [('electric', 12450, 12512)])
        self.assertEqual((kwargs['billing_year_be'], kwargs['billing_month']), (2569, 11))


class TenantChangeSamePeriodTests(NoDbTestCase):
    """ผู้เช่าเก่าออกและผู้เช่าใหม่เข้าในรอบเดียวกัน -- มิเตอร์เดียวมีเลขอ่านสัญญาละแถว (ผู้ใช้สั่ง 2026-12-25)"""
    CONTRACTS = [
        {'contract_no': 7, 'contract_code': 'OLD/2569', 'customer_id': 'c1', 'customer_name': 'คนเก่า', 'has_reading': True},
        {'contract_no': 9, 'contract_code': 'NEW/2569', 'customer_id': 'c2', 'customer_name': 'คนใหม่', 'has_reading': False},
    ]

    def call(self, req, save_error=None, contracts=None):
        with mock.patch.object(services, 'fetch_subarea_meters', return_value=EditMeterReadingTests.SUBAREA), \
                mock.patch.object(services, 'fetch_reading_periods', return_value=[(2569, 11)]), \
                mock.patch.object(services, 'fetch_period_contracts', return_value=contracts or self.CONTRACTS), \
                mock.patch.object(services, 'fetch_readings_for_meters', return_value={}) as readings, \
                mock.patch.object(services, 'fetch_reading_history', return_value={}) as history, \
                mock.patch.object(services, 'fetch_phase_options', return_value=[]), \
                mock.patch.object(services, 'save_subarea_meters', side_effect=save_error,
                                  return_value=([], {'water': None, 'electric': 2})) as save:
            resp = dashboard_view.edit_meter(req, 'S1')
        return resp, save, readings, history

    def post(self, contract):
        return make_request('post', '/dashboard/edit/S1/', {
            'electric_enable': 'on', 'electric_meter_no': 'E1', 'electric_reading_before': '100',
            'electric_reading_after': '110', 'billing_year': '2569', 'billing_month': '11',
            'confirm_unusual': '1', 'contract': contract})

    def test_choose_contract_and_read_only_its_rows(self):
        resp, _, readings, history = self.call(make_request('get', '/dashboard/edit/S1/?year=2569&month=11&contract=9'))
        body = resp.content.decode()
        self.assertIn('contract=7"', body)
        self.assertIn('<input type="hidden" name="contract" value="9">', body)
        self.assertEqual(readings.call_args.args[3], 9)
        self.assertEqual(history.call_args.kwargs['contract_id'], 9)
        # ไม่ระบุ = สัญญาที่มีเลขรอบนี้อยู่แล้ว
        self.assertIn('name="contract" value="7"', self.call(
            make_request('get', '/dashboard/edit/S1/?year=2569&month=11'))[0].content.decode())

    def test_single_contract_shows_no_picker(self):
        body = self.call(make_request('get', '/dashboard/edit/S1/?year=2569&month=11'),
                         contracts=self.CONTRACTS[:1])[0].content.decode()
        self.assertNotIn('aria-label="เลือกสัญญา"', body)

    def test_save_goes_to_chosen_contract(self):
        resp, save, *_ = self.call(self.post('9'))
        self.assertEqual((save.call_args.kwargs['contract_id'], save.call_args.kwargs['contract_code']), (9, 'NEW/2569'))
        self.assertTrue(resp.url.endswith('contract=9'))

    def test_unknown_contract_is_not_saved(self):
        resp, save, *_ = self.call(self.post('555'))
        save.assert_not_called()
        self.assertIn('ไม่พบสัญญาที่เลือก', resp.content.decode())

    def test_overlap_message_is_shown(self):
        resp, *_ = self.call(self.post('9'), save_error=services.ReadingOverlapError('เลขทับกัน'))
        self.assertIn('เลขทับกัน', resp.content.decode())

    def test_billed_reading_is_locked_on_page_and_message_shown(self):
        billed = {2: {'Reading_before': 100, 'Reading_after': 105, 'Contract_id': 9, 'Contract_code': 'NEW/2569',
                      'Units_used': Decimal('5'), 'Amount': Decimal('25'), 'Contract_fi_doc': 'D1'}}
        with mock.patch.object(dashboard_view, '_reading_inputs', wraps=dashboard_view._reading_inputs) as inputs:
            resp, *_ = self.call(self.post('9'), save_error=services.ReadingBilledError('ตั้งหนี้แล้วห้ามแก้'))
        self.assertIn('ตั้งหนี้แล้วห้ามแก้', resp.content.decode())
        args = inputs.call_args.args
        # เด้งกลับจาก POST ต้องเห็นเลขที่ตั้งหนี้จริง ไม่ใช่เลขที่พยายามแก้
        self.assertEqual(dashboard_view._reading_inputs('electric', args[1], billed, {}, args[4]),
                         {'before': 100, 'after': 105, 'prefilled': False, 'locked': True})
        with mock.patch.object(dashboard_view, '_reading_inputs', return_value={
                'before': 100, 'after': 105, 'prefilled': False, 'locked': True}):
            body = self.call(make_request('get', '/dashboard/edit/S1/?year=2569&month=11'))[0].content.decode()
        self.assertEqual(body.count('readonly title="ตั้งหนี้ SAP แล้ว แก้ไม่ได้"'), 4)

    def test_overlap_blocks_commit(self):
        def handler(sql, params):
            if 'b.Reading_before < a.Reading_after' in sql:
                return ('S1', 'E1', 'OLD', 90, 105, 'NEW', 100, 110)
            return (77,) if 'sp_Contract' in sql else None
        conn, _ = fake_connection(handler)
        with mock.patch.object(meter_service, 'get_db_connection', return_value=conn), \
                self.assertRaisesMessage(services.ReadingOverlapError, 'OLD 90 → 105'):
            meter_service.save_meter_reading(1, 2569, 11, 100, 110, 'bob', contract_id=9)
        conn.commit.assert_not_called()

    def test_history_continues_from_previous_contract_of_same_period(self):
        conn, cursor = fake_connection(lambda sql, params: [
            (2, 2569, 11, 105, Decimal('5'), 1), (2, 2569, 10, 90, Decimal('60'), 2)])
        with mock.patch.object(billing, 'get_db_connection', return_value=conn):
            info = billing.fetch_reading_history([2], 2569, 11, contract_id=9)[2]
        self.assertEqual((info['last_after'], info['last_period']), (105, (11, 2569)))
        self.assertEqual(info['avg_units'], Decimal('60.00'))      # ไม่เฉลี่ยรวมเดือนที่ใช้ไม่เต็ม
        self.assertEqual(cursor.executed[0][1], (2, 256911, 256911, 9, 3))


class SavedAmountDisplayTests(NoDbTestCase):
    """ยอดที่ระบบคิดไว้ต้องเห็นบนหน้าจอ -- ไม่มีช่องกรอกยอดเอง (ผู้ใช้ 2026-12-15)"""

    def test_edit_page_shows_saved_units_and_amount(self):
        reading = {2: {'Reading_before': 12450, 'Reading_after': 12512, 'Contract_id': 7, 'Contract_code': 'C/1',
                       'Units_used': Decimal('9920'), 'Amount': Decimal('59520'), 'Contract_fi_doc': None}}
        with mock.patch.object(services, 'fetch_subarea_meters', return_value=EditMeterReadingTests.SUBAREA), \
                mock.patch.object(services, 'fetch_reading_periods', return_value=[(2569, 5), (2569, 11)]), \
                mock.patch.object(services, 'fetch_period_contracts', return_value=[]), \
                mock.patch.object(services, 'fetch_readings_for_meters', return_value=reading), \
                mock.patch.object(services, 'fetch_reading_history', return_value={}), \
                mock.patch.object(services, 'fetch_phase_options', return_value=[]):
            body = dashboard_view.edit_meter(make_request('get', '/dashboard/edit/S1/?year=2569&month=11'),
                                             'S1').content.decode()
        self.assertIn('data-saved-amount', body)
        self.assertIn('59,520.00', body)
        self.assertIn('ยังไม่ตั้งหนี้', body)

    def test_dashboard_lists_latest_amounts(self):
        row = {'Location_id': 'L1', 'Area_id': 'A1', 'SubArea_id': 'S1', 'SubArea_name': 'n',
               'water_meter_no': 'W1', 'electric_meter_no': 'E1', 'water_meter_count': 1, 'electric_meter_count': 1,
               'contract_id': 7, 'contract_code': 'C/1', 'customer_id': 'x', 'customer_name': 'y'}
        latest = {'S1': {'year': 2569, 'month': 11, 'water': Decimal('260'), 'electric': None, 'unbilled': 2,
                         'water_reading': (0, 64830), 'electric_reading': (2194, None)}}
        with mock.patch.object(services, 'fetch_subareas', return_value=[row]), \
                mock.patch.object(services, 'fetch_latest_amounts', return_value=latest), \
                mock.patch.object(services, 'fetch_dashboard_stats', return_value=dict.fromkeys(
                    ('contract_count', 'electric_count', 'pending_gen', 'water_count'), 0)):
            body = dashboard_view.dashboard(make_request('get', '/dashboard/meters/')).content.decode()
        self.assertIn('ยอดรอบล่าสุด (บาท)', body)
        self.assertIn('พ.ย. 2569', body)
        self.assertIn('น้ำ 260.00', body)
        self.assertIn('ก่อน 0 → หลัง 64,830', body)
        self.assertIn('ก่อน 2,194 → หลัง —', body)
        self.assertIn('?year=2569&month=11', body)     # เปิดรอบที่มีเลข ไม่ใช่เดือนปัจจุบัน
        self.assertIn('ไฟ —', body)          # มีมิเตอร์ไฟแต่ยังคิดยอดไม่ได้
        self.assertIn('ยังไม่ตั้งหนี้', body)


class PlaceLabelTests(NoDbTestCase):
    def test_drops_area_already_in_subarea_name(self):
        self.assertEqual(dashboard_view._place_label('ภายในโรงอาหารโภชนาคารสีเขียว ชั้น 1',
                                                     'โรงอาหารโภชนาคารสีเขียว ชั้น 1 (ล็อคที่ 11)'),
                         'โรงอาหารโภชนาคารสีเขียว ชั้น 1 (ล็อคที่ 11)')

    def test_keeps_both_when_different(self):
        self.assertEqual(dashboard_view._place_label('อาคารนวัตกรรม', 'ร้านกาแฟ'), 'อาคารนวัตกรรม · ร้านกาแฟ')
        self.assertEqual(dashboard_view._place_label(None, None), '—')
        self.assertEqual(dashboard_view._place_label('อาคาร A', None), 'อาคาร A')


class InvoiceRowTests(NoDbTestCase):
    def line(self, **kw):
        data = {'Line_source': 'M', 'Contract_type_price_id': '8', 'Contract_type_price_desc': 'ค่าไฟฟ้า',
                'Period': '202611', 'period_label': 'พ.ย. 2569', 'Meter_no': 'E1', 'Amount': Decimal('100'),
                'Units_used': Decimal('50'), 'Ct_multiplier': Decimal('1'), 'Contract_fi_doc': 'D1'}
        data.update(kw)
        data['description'] = data['Contract_type_price_desc']
        return data

    def test_single_meter_still_gets_heading_and_subtotal(self):
        # แบบร่าง 2026-12-14: มิเตอร์ตัวเดียวก็แยก หัวข้อ / เลขมิเตอร์ / รวม
        rows = invoice_view.build_invoice_rows([self.line(
            Contract_type_price_id='9', Contract_type_price_desc='ค่าน้ำ', Meter_no='W0002',
            Reading_before=547, Reading_after=549, Units_used=None, Amount=Decimal('40'))])
        self.assertEqual([r['kind'] for r in rows], ['group', 'child', 'subtotal'])
        self.assertEqual([r['no'] for r in rows], [1, None, None])
        self.assertEqual(rows[0]['description'], 'ค่าน้ำ')
        self.assertEqual(rows[1]['description'], 'เลขมิเตอร์ W1: W0002')
        self.assertEqual(rows[1]['units_label'], '2')          # ไม่มี Units_used -> หลัง − ก่อน
        self.assertEqual((rows[2]['description'], rows[2]['Amount']), ('รวมค่าน้ำ', Decimal('40')))

    def test_multiple_meters_grouped_under_heading(self):
        rows = invoice_view.build_invoice_rows([
            self.line(Line_source='I', Contract_type_price_id='1', Contract_type_price_desc='ค่าเช่า',
                      Meter_no=None, Amount=Decimal('5000')),
            self.line(Meter_no='E1', Amount=Decimal('59520'), Units_used=Decimal('9920'),
                      Ct_multiplier=Decimal('160')),
            self.line(Meter_no='E2', Amount=Decimal('1128')),
        ])
        self.assertEqual([r['kind'] for r in rows], ['line', 'group', 'child', 'child', 'subtotal'])
        self.assertEqual([r['no'] for r in rows], [1, 2, None, None, None])
        self.assertEqual(rows[1]['description'], 'ค่าไฟฟ้า')
        self.assertNotIn('Amount', rows[1])                     # หัวข้อไม่มียอด
        self.assertEqual(rows[1]['Contract_fi_doc'], 'D1')   # เลขเอกสารอยู่ที่หัวข้อ ไม่ซ้ำ
        self.assertEqual(rows[2]['description'], 'เลขมิเตอร์ E1: E1')
        self.assertEqual(rows[3]['description'], 'เลขมิเตอร์ E2: E2')
        self.assertEqual(rows[2]['units_label'], '9,920')
        self.assertEqual(rows[2]['note'], 'CT ×160')
        self.assertNotIn('note', rows[3])
        self.assertEqual(rows[4]['Amount'], Decimal('60648'))

    def test_meters_of_two_periods_share_one_heading(self):
        rows = invoice_view.build_invoice_rows([self.line(Meter_no='E1'),
                                                self.line(Meter_no='E1', Period='202612')])
        self.assertEqual([r['kind'] for r in rows], ['group', 'child', 'child', 'subtotal'])

    def test_loss_note_with_and_without_ct(self):
        rows = invoice_view.build_invoice_rows([
            self.line(Meter_no='E1', Units_used=Decimal('5814'), Ct_multiplier=Decimal('50'),
                      Loss_pct=Decimal('2')),
        ])
        self.assertEqual((rows[1]['note'], rows[1]['units_label']), ('สูญเสีย 2% · CT ×50', '5,814'))
        rows = invoice_view.build_invoice_rows([
            self.line(Meter_no='E1', Units_used=Decimal('140.76'), Loss_pct=Decimal('2')),
        ])
        self.assertEqual((rows[1]['note'], rows[1]['units_label']), ('สูญเสีย 2%', '140.76'))


class K2MeterLookupTests(NoDbTestCase):
    def test_cte_looks_up_register_for_k2_utility_lines(self):
        from meters.services import invoice as invoice_service
        sql = invoice_service._LINES_CTE
        self.assertIn('FROM dbo.Contract_meter_tr b', sql)
        self.assertIn('m.SubArea_id = i.SubArea_id', sql)
        self.assertIn('WHEN mb.cnt = 1 THEN mb.no', sql)        # ใช้เฉพาะเมื่อพบตัวเดียว

    def test_k2_line_with_meter_gets_suffix_and_groups(self):
        def k2(meter, amount):
            return {'Line_source': 'I', 'Contract_type_price_id': '8', 'Contract_type_price_desc': 'ค่าไฟฟ้า',
                    'description': 'ค่าไฟฟ้า', 'Period': '202611', 'period_label': 'พ.ย. 2569',
                    'Meter_no': meter, 'Amount': Decimal(amount), 'Contract_fi_doc': 'D1'}
        rows = invoice_view.build_invoice_rows([k2('9424964', '800')])
        self.assertEqual(rows[1]['description'], 'เลขมิเตอร์ E1: 9424964')
        self.assertEqual(rows[1]['units_label'], '')           # งวด K2 ไม่มีเลขอ่าน
        rows = invoice_view.build_invoice_rows([k2('A', '1'), k2('B', '2')])
        self.assertEqual([r['kind'] for r in rows], ['group', 'child', 'child', 'subtotal'])

    def test_k2_line_without_meter_is_unchanged(self):
        rows = invoice_view.build_invoice_rows([{
            'Line_source': 'I', 'Contract_type_price_id': '8', 'Contract_type_price_desc': 'ค่าไฟฟ้า',
            'description': 'ค่าไฟฟ้า', 'Period': '202611', 'Meter_no': None, 'Amount': Decimal('5')}])
        self.assertEqual((rows[0]['kind'], rows[0]['description']), ('line', 'ค่าไฟฟ้า'))
