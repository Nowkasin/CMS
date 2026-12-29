import datetime
import io
import json
from decimal import Decimal
from unittest import mock

from django.test import override_settings
from openpyxl import Workbook

from meters.services import excel_import

from .helpers import NoDbTestCase, fake_connection

HEADERS = [
    'ปีที่สร้างสัญญา', 'เลขที่สัญญา', 'รหัสสัญญา', 'Area_id', 'SubArea_id',
    'ยืนยันพื้นที่ที่คิดค่าน้ำ', 'เลขประจำเครื่องวัดน้ำ',
    'เลขที่อ่านครั้งหลัง ตย. พ.ค.69', 'เลขที่อ่านครั้งก่อน',
]


def make_workbook(rows, sheet='สัญญาปี2569_น้ำประปา', headers=HEADERS):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


class ParseExcelTests(NoDbTestCase):
    def setUp(self):
        patches = [
            mock.patch.object(excel_import, 'find_subarea', return_value=('L1', 'A1', 'S1', 'n')),
            mock.patch.object(excel_import, 'find_contract_by_code', return_value=(99, 'C1')),
            mock.patch.object(excel_import, 'find_registered_meter', return_value=None),
        ]
        self.mocks = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)

    def parse(self, rows, **kwargs):
        return excel_import.parse_excel_staged(make_workbook(rows, **kwargs))

    def test_rows_are_json_serializable(self):
        # เซลล์วันที่เคยหลุดลง session ตรงๆ แล้วพังตอน Django บันทึก session (หน้า 500)
        out = self.parse([[datetime.datetime(2026, 1, 5), 12, 'C1', 'A1', 'S1', 1, 'M1', 20, 10]])
        json.dumps(out['rows'])
        self.assertEqual(out['rows'][0]['contract_year'], '5/1/2569')

    def test_float_meter_number_and_text_confirm(self):
        out = self.parse([[2569, 12, ' C1 ', 'A1', 'S1', '1', 12345.0, 20, 10]])
        row = out['rows'][0]
        self.assertEqual(row['status'], 'ok')
        self.assertEqual(row['meter_no'], '12345')
        self.assertEqual(row['contract_code'], 'C1')
        self.assertEqual(row['db_contract_id'], 99)

    def test_no_meter_is_skipped(self):
        out = self.parse([[2569, 12, 'C1', 'A1', 'S1', 1, 'ไม่มีมิเตอร์', None, None]])
        self.assertEqual(out['rows'][0]['status'], 'skip')

    def test_reading_after_less_than_before_is_error(self):
        out = self.parse([[2569, 12, 'C1', 'A1', 'S1', 1, 'M1', 5, 10]])
        self.assertEqual(out['rows'][0]['status'], 'error')

    def test_missing_after_reading_warns_not_saved(self):
        row = self.parse([[2569, 12, 'C1', 'A1', 'S1', 1, 'M1', None, 10]])['rows'][0]
        self.assertEqual(row['status'], 'ok')
        self.assertIn('ยังไม่มีเลขหลัง', row['reading_warning'])

    def test_duplicate_in_file_is_skipped(self):
        row = [2569, 12, 'C1', 'A1', 'S1', 1, 'M1', 20, 10]
        out = self.parse([row, row])
        self.assertEqual([r['status'] for r in out['rows']], ['ok', 'skip'])

    def test_same_meter_under_two_contracts_is_kept(self):
        # เปลี่ยนผู้เช่ากลางรอบ: คนเก่า 10->15 คนใหม่ 15->20 บนมิเตอร์เดียวกัน
        self.mocks[1].side_effect = lambda code: ({'OLD': 7, 'NEW': 9}[code], code)
        out = self.parse([[2569, 7, 'OLD', 'A1', 'S1', 1, 'M1', 15, 10], [2569, 9, 'NEW', 'A1', 'S1', 1, 'M1', 20, 15]])
        self.assertEqual([(r['status'], r['db_contract_id']) for r in out['rows']], [('ok', 7), ('ok', 9)])

    def test_lookups_are_cached_per_file(self):
        rows = [[2569, 12, 'C1', 'A1', 'S1', 1, f'M{i}', 20, 10] for i in range(5)]
        self.parse(rows)
        find_subarea, find_contract, _ = self.mocks
        self.assertEqual(find_subarea.call_count, 1)
        self.assertEqual(find_contract.call_count, 1)

    @override_settings(EXCEL_UPLOAD_MAX_ROWS=2)
    def test_row_limit_stops_before_more_lookups(self):
        rows = [[2569, 12, 'C1', 'A1', f'S{i}', 1, 'M1', 20, 10] for i in range(10)]
        with self.assertRaisesMessage(ValueError, 'เกิน'):
            self.parse(rows)
        self.assertLessEqual(self.mocks[0].call_count, 2)

    def test_missing_contract_sheets(self):
        with self.assertRaisesMessage(ValueError, 'ไม่พบชีทสัญญา'):
            self.parse([], sheet='Sheet1')

    def test_missing_required_column(self):
        with self.assertRaisesMessage(ValueError, 'หาคอลัมน์ไม่เจอ'):
            self.parse([], headers=HEADERS[:-1])


class AmountCheckTests(NoDbTestCase):
    """ยอดในไฟล์ต่างจากที่ระบบคิด = เตือนอย่างเดียว ยังนำเข้าได้ (ผู้ใช้สั่ง 2026-12-15)"""
    HEADERS_AMT = HEADERS + ['จำนวนเงินที่ต้องชำระ']

    def parse(self, amount, registered=None):
        with mock.patch.object(excel_import, 'find_subarea', return_value=('L1', 'A1', 'S1', 'n')), \
                mock.patch.object(excel_import, 'find_contract_by_code', return_value=(99, 'C1')), \
                mock.patch.object(excel_import, 'find_registered_meter', return_value=registered):
            # น้ำ 215 -> 231 = 16 หน่วย x 20 บาท (ราคาเริ่มต้น) = 320
            out = excel_import.parse_excel_staged(
                make_workbook([[2569, 12, 'C1', 'A1', 'S1', 1, 'W1', 231, 215, amount]], headers=self.HEADERS_AMT))
        return out['rows'][0], out['summary']

    def test_matching_amount_has_no_warning(self):
        row, summary = self.parse(320)
        self.assertEqual((row['status'], row['amount_warning'], summary['amount_mismatch']), ('ok', '', 0))
        self.assertEqual(self.parse(320.6)[0]['amount_warning'], '')    # เศษจากการปัดไม่เกิน 1 บาท

    def test_different_amount_warns_but_still_imports(self):
        row, summary = self.parse('400.50')
        self.assertEqual(row['status'], 'ok')
        self.assertIn('ยอดในไฟล์ 400.50 บาท ไม่ตรงกับที่ระบบคิด 320.00 บาท', row['amount_warning'])
        self.assertEqual(summary['amount_mismatch'], 1)
        json.dumps(row)

    def test_registered_meter_uses_its_own_price(self):
        billing = {'multiplier': Decimal('1.00'), 'unit_price': Decimal('25.00'), 'loss_pct': Decimal('0.00')}
        row, _ = self.parse(400, registered=(7, 'PHY', billing))
        self.assertEqual((row['status'], row['amount_warning']), ('duplicate', ''))

    def test_no_amount_column_no_check(self):
        row, summary = self.parse(None)
        self.assertEqual((row['amount_warning'], summary['amount_mismatch']), ('', 0))
        self.assertEqual(row['amount_calc'], 320.0)      # ไม่มียอดในไฟล์ก็ยังบอกยอดที่ระบบจะบันทึก


class ReadingBelowPreviousTests(NoDbTestCase):
    """เลขหลังในไฟล์ต้องไม่น้อยกว่าเลขหลังรอบก่อนที่บันทึกไว้ -- น้อยกว่า = error"""

    def run_check(self, rows, history):
        parsed = {'rows': rows, 'summary': {'duplicate': sum(r['status'] == 'duplicate' for r in rows),
                                            'error': 0}}
        with mock.patch.object(excel_import, 'fetch_reading_history', return_value=history) as fetch:
            excel_import.flag_readings_below_previous(parsed, 2569, 11)
        return parsed, fetch

    def test_after_below_previous_is_error_equal_or_above_ok(self):
        rows = [{'status': 'duplicate', 'existing_meter_id': m, 'reading_after': after, 'message': ''}
                for m, after in ((1, 450), (2, 500), (3, 600))]
        history = {m: {'last_after': Decimal('500'), 'last_period': (10, 2569)} for m in (1, 2, 3)}
        parsed, fetch = self.run_check(rows, history)
        self.assertEqual([r['status'] for r in rows], ['error', 'duplicate', 'duplicate'])
        self.assertIn('เลขหลัง (450) น้อยกว่าเลขหลังรอบ 10/2569 ที่บันทึกไว้ (500)', rows[0]['message'])
        self.assertEqual(parsed['summary'], {'duplicate': 2, 'error': 1})
        self.assertEqual(fetch.call_args.args[1:], (2569, 11))

    def test_new_meter_missing_reading_or_no_history_is_skipped(self):
        rows = [{'status': 'ok', 'reading_after': 1},
                {'status': 'duplicate', 'existing_meter_id': 2, 'reading_after': None},
                {'status': 'duplicate', 'existing_meter_id': 3, 'reading_after': 1}]
        parsed, fetch = self.run_check(rows, {})
        self.assertEqual([r['status'] for r in rows], ['ok', 'duplicate', 'duplicate'])
        self.assertEqual(fetch.call_args.args[0], [3])


class BilledReadingTests(NoDbTestCase):
    """เลขอ่านที่ตั้งหนี้ SAP แล้วห้ามแก้ด้วย Excel (ผู้ใช้สั่ง 2026-12-28)"""

    def test_only_changed_billed_rows_become_errors(self):
        rows = [{'status': 'duplicate', 'existing_meter_id': m, 'db_contract_id': 9, 'message': '',
                 'reading_before': 10, 'reading_after': 20} for m in (1, 2, 3, 4, 5)]
        saved = [(1, 9, 'D1', 10, 19),       # ตั้งหนี้แล้ว เลขต่าง
                 (2, 9, 'D2', 10, 20),       # ตั้งหนี้แล้ว เลขเท่าเดิม
                 (3, 9, None, 10, 19),       # ยังไม่ตั้งหนี้
                 (4, None, 'D4', 10, 19),    # แถวเก่าไม่มีสัญญา ตั้งหนี้แล้ว
                 (5, 8, 'D5', 10, 19)]       # ของสัญญาอื่น
        conn, _ = fake_connection(lambda sql, params: saved)
        parsed = {'rows': rows, 'summary': {'duplicate': 5, 'error': 0}}
        with mock.patch.object(excel_import, 'get_db_connection', return_value=conn):
            excel_import.flag_billed_readings(parsed, 2569, 11)
        self.assertEqual([r['status'] for r in rows], ['error', 'duplicate', 'duplicate', 'error', 'duplicate'])
        self.assertIn('ตั้งหนี้ SAP แล้ว (เอกสาร D1)', rows[0]['message'])
        self.assertEqual(parsed['summary'], {'duplicate': 3, 'error': 2})


class PeriodWarningTests(NoDbTestCase):
    """เตือนเลือกรอบบิลผิด (ขั้นที่ 1) -- เตือนอย่างเดียว"""
    MONTHS = ['ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.']

    def warn(self, rows, history=None, month=11, year=2569):
        with mock.patch.object(excel_import, 'fetch_reading_history', return_value=history or {}) as fetch:
            return excel_import.period_warnings(rows, year, month, self.MONTHS), fetch

    def test_read_dates_in_other_month_warn(self):
        rows = [{'status': 'ok', 'read_date': f'{d}/5/2569'} for d in (25, 26, 27)]
        warnings, _ = self.warn(rows)
        self.assertEqual(len(warnings), 1)
        self.assertIn('พ.ค. 2569', warnings[0])

    def test_read_dates_in_selected_or_next_month_ok(self):
        rows = [{'status': 'ok', 'read_date': '28/11/2569'}, {'status': 'ok', 'read_date': '2/12/2569'},
                {'status': 'ok', 'read_date': '1/12/2026'}, {'status': 'ok', 'read_date': 'ไม่ทราบ'}]
        self.assertEqual(self.warn(rows)[0], [])
        # ธ.ค. -> เดือนถัดไปคือ ม.ค. ปีหน้า
        self.assertEqual(self.warn([{'status': 'ok', 'read_date': '3/1/2570'}], month=12)[0], [])

    def test_reading_before_mismatch_with_previous_month_warns(self):
        rows = [{'status': 'duplicate', 'existing_meter_id': m, 'reading_before': 100} for m in (1, 2, 3)]
        history = {1: {'last_after': 500, 'last_period': (10, 2569)},
                   2: {'last_after': 600, 'last_period': (10, 2569)},
                   3: {'last_after': 100, 'last_period': (10, 2569)}}
        warnings, fetch = self.warn(rows, history)
        self.assertEqual(len(warnings), 1)
        self.assertIn('2 จาก 3', warnings[0])
        self.assertEqual(fetch.call_args.args[1:], (2569, 11))

    def test_minority_mismatch_or_older_history_is_quiet(self):
        rows = [{'status': 'duplicate', 'existing_meter_id': m, 'reading_before': 100} for m in (1, 2, 3)]
        history = {1: {'last_after': 999, 'last_period': (10, 2569)},
                   2: {'last_after': 100, 'last_period': (10, 2569)},
                   3: {'last_after': 777, 'last_period': (8, 2569)}}   # ไม่ใช่เดือนก่อนหน้า = ไม่เทียบ
        self.assertEqual(self.warn(rows, history)[0], [])

    def test_skipped_rows_and_new_meters_are_ignored(self):
        rows = [{'status': 'skip', 'read_date': '1/5/2569', 'existing_meter_id': 1, 'reading_before': 1},
                {'status': 'ok', 'reading_before': 5}]
        warnings, fetch = self.warn(rows)
        self.assertEqual(warnings, [])
        fetch.assert_not_called()
