"""หน้าดาวน์โหลด Excel -- SQL Server mock ทั้งหมด"""
import datetime
import importlib
import time
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.test import RequestFactory
from django.urls import resolve

from meters import services
from meters.permissions import ACCESS_CHECKED_AT_KEY

from .helpers import NoDbTestCase

download_view = importlib.import_module('meters.views.download')
workbook = importlib.import_module('meters.services.download_workbook')


def make_request(path='/download/', method='get', data=None):
    req = getattr(RequestFactory(), method)(path, data or {}, HTTP_HOST='localhost')
    req.user = User(username='bob')
    req.session = SessionStore()
    req.session['cms_permissions'] = {'excel_download': True}
    req.session['cms_dept_code'] = '5024'   # กายภาพ -- แถวทดสอบ Owner_unit ว่าง = กายภาพ
    req.session[ACCESS_CHECKED_AT_KEY] = int(time.time())
    req.resolver_match = resolve(path.split('?')[0])
    return req


def meter_row(**overrides):
    data = {
        'Contract_id': 1, 'Contract_code': 'AI1/2569', 'Contract_year': '2569', 'Customer_id': 'C1',
        'TaxNumber': '1', 'CompanyName': 'ร้านทดสอบ', 'Contract_Location_seq': 1, 'Location_id': 'L1',
        'Location_name': 'อาคาร', 'Area_id': 'A', 'Area_name': 'พื้นที่', 'SubArea_id': 'A10',
        'Contract_area_desc': '', 'Status_contract_Desc': 'สัญญา', 'Meter_id': 10, 'Meter_no': '1014',
        'Phase_type': None, 'Contract_read_number_before': 1200, 'Contract_read_number_after': 1218,
        'Contract_effective_date': datetime.date(2026, 11, 30), 'Contract_Installment_amt': Decimal('1306.00'),
        'Contract_duedate': None, 'Notify_date': None, 'Termination_case': None,
        'Last_installment_period': None, 'Reading_source': 'reading_tr',
    }
    data.update(overrides)
    return data


class DownloadFormTests(NoDbTestCase):
    def call(self, water, electric, path='/download/', data=None):
        def fetch(meter_type_cd, year_be, month):
            return [dict(r) for r in (water if meter_type_cd == 9 else electric)]
        with mock.patch.object(services, 'fetch_contracts_for_download', side_effect=fetch) as fetched:
            resp = download_view.download_form(make_request(path, data=data))
        return resp, resp.content.decode(), fetched

    def test_opens_current_month_without_searching(self):
        resp, html, fetched = self.call([meter_row()], [])
        self.assertEqual(resp.status_code, 200)
        today = datetime.date.today()
        args = fetched.call_args_list[0].args
        self.assertEqual(args[2], today.month)
        self.assertIn('id="rowsBody"', html)
        self.assertIn('aria-current="page"', html)
        self.assertNotIn('>ค้นหา<', html)

    def test_amount_formatted_and_row_data_for_totals(self):
        _, html, _ = self.call([meter_row()], [meter_row(Meter_id=20, Meter_no='E552',
                                                        Contract_Installment_amt=Decimal('552.5'))])
        self.assertIn('1,306.00', html)
        self.assertIn('data-water-amt="1306.00"', html)
        self.assertIn('data-electric-amt="552.5"', html)
        self.assertIn('data-status="complete"', html)
        self.assertIn('1200 → 1218', html)

    def test_incomplete_rows_are_flagged(self):
        water = [meter_row(Contract_read_number_after=None)]
        electric = [meter_row(Meter_id=20, Contract_Installment_amt=None)]
        _, html, _ = self.call(water, electric)
        self.assertIn('data-status="incomplete"', html)
        self.assertIn('ยังไม่มีเลขอ่าน', html)
        self.assertIn('ยังไม่มียอด', html)
        rows = workbook.merge_water_electric(
            [meter_row(Contract_read_number_after=None, _slot=1)],
            [meter_row(Meter_id=20, Contract_Installment_amt=None, _slot=1)],
        )
        self.assertEqual(rows[0]['issues'], ['น้ำยังไม่มีเลขอ่าน', 'ไฟยังไม่มียอดเงิน'])

    def test_zero_reading_and_amount_count_as_complete(self):
        rows = workbook.merge_water_electric(
            [meter_row(Contract_read_number_before=0, Contract_read_number_after=0,
                       Contract_Installment_amt=Decimal('0'), _slot=1)], [])
        self.assertEqual(rows[0]['issues'], [])

    def test_grace_badge_is_amber_and_filter_shown(self):
        _, html, _ = self.call([meter_row(Last_installment_period='202612', Termination_case=1)], [])
        self.assertIn('data-grace="1"', html)
        self.assertIn('data-row-filter="grace"', html)
        self.assertIn('ผ่อนผันถึง', html)
        self.assertNotIn('bg-rose-50', html)

    def test_prev_next_cross_year_and_month_links(self):
        _, html, _ = self.call([meter_row()], [], data={'year': '2570', 'month': '1'})
        self.assertIn('href="?year=2569&amp;month=12"', html)
        self.assertIn('href="?year=2570&amp;month=2"', html)
        self.assertIn('data-keep-query', html)
        _, html, _ = self.call([meter_row()], [], data={'year': '2569', 'month': '12'})
        self.assertIn('href="?year=2570&amp;month=1"', html)

    def test_search_includes_meter_numbers_and_chips(self):
        _, html, _ = self.call([meter_row(Meter_no='W-77')], [meter_row(Meter_id=20, Meter_no='E-552')])
        self.assertIn('w-77 e-552', html)
        for key in ('all', 'complete', 'incomplete', 'selected'):
            self.assertIn(f'data-row-filter="{key}"', html)
        self.assertNotIn('data-row-filter="grace"', html)

    def test_mobile_row_total_only_when_complete(self):
        rows = workbook.merge_water_electric(
            [meter_row(_slot=1)], [meter_row(Meter_id=20, Contract_Installment_amt=Decimal('552.50'), _slot=1)])
        self.assertEqual(rows[0]['row_total'], Decimal('1858.50'))
        rows = workbook.merge_water_electric(
            [meter_row(Contract_Installment_amt=None, _slot=1)], [])
        self.assertIsNone(rows[0]['row_total'])
        _, html, _ = self.call([meter_row()], [meter_row(Meter_id=20, Contract_Installment_amt=Decimal('552.50'))])
        self.assertIn('1,858.50', html)

    def test_bad_period_does_not_query(self):
        resp, html, fetched = self.call([meter_row()], [], path='/download/', data={'year': 'abc', 'month': '5'})
        fetched.assert_not_called()
        self.assertNotIn('id="rowsBody"', html)
        self.assertIn('role="alert"', html)

    def test_empty_period_message(self):
        _, html, _ = self.call([], [])
        self.assertIn('ไม่มีสัญญาที่ผูกมิเตอร์น้ำหรือไฟ', html)
        self.assertNotIn('id="downloadBtn"', html)

    def test_keeps_tour_and_form_contract(self):
        _, html, _ = self.call([meter_row()], [])
        for needle in ('data-tour="period"', 'data-tour="download"', 'id="selectAllRows"',
                       'name="selected_rows"', 'name="month"', 'name="year"', 'id="rowSearch"'):
            self.assertIn(needle, html)


class DownloadDocTypeTests(NoDbTestCase):
    def test_sustain_meter_rows_use_doc_type_61(self):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        workbook._write_electric_sheet(ws, [meter_row(_seq=1, Owner_unit='SUS'),
                                                 meter_row(_seq=2, Owner_unit=None)])
        col = workbook.ELECTRIC_HEADERS.index('Document Type ส่วนพัฒนากายภาพ = DR, ส่วนพัฒนาความยั่งยืน = 61') + 1
        self.assertEqual([ws.cell(row=i, column=col).value for i in (2, 3)], ['61', 'DR'])


class DownloadCtLossColumnTests(NoDbTestCase):
    """คอลัมน์ CT / ตัวคูณ / ค่าสูญเสีย ในไฟล์ค่าไฟ -- แสดงให้ตรวจ หน้านำเข้าต้องไม่อ่าน"""

    def sheet(self, *rows):
        from openpyxl import Workbook
        ws = Workbook().active
        workbook._write_electric_sheet(ws, list(rows))
        return ws

    def values(self, ws, row):
        start = workbook.ELECTRIC_HEADERS.index('อัตรา CT (แสดงเท่านั้น)') + 1
        return [ws.cell(row=row, column=start + i).value for i in range(3)]

    def test_reading_snapshot_wins_over_meter_master(self):
        ws = self.sheet(
            meter_row(_seq=1, Rd_ct_multiplier=Decimal('160.00'), Rd_loss_pct=Decimal('2.00'),
                      Ct_flag=True, Ct_primary=400, Loss_pct=Decimal('5.00')),
            meter_row(_seq=2, Ct_flag=True, Ct_primary=800, Loss_pct=Decimal('2.00')),
            meter_row(_seq=3, Ct_flag=False, Ct_primary=None, Loss_pct=None),
        )
        self.assertEqual(self.values(ws, 2), ['ไม่ระบุอัตรา', Decimal('160.00'), Decimal('2.00')])
        self.assertEqual(self.values(ws, 3), ['800/5', Decimal('160.00'), Decimal('2.00')])
        self.assertEqual(self.values(ws, 4), ['ไม่มี CT', Decimal('1.00'), Decimal('0.00')])

    def test_row_lengths_match_headers(self):
        ws = self.sheet(meter_row(_seq=1))
        self.assertEqual(ws.max_column, len(workbook.ELECTRIC_HEADERS))

    def test_import_still_maps_columns_by_name_and_ignores_new_ones(self):
        from meters.services.excel_import import build_column_map
        col = build_column_map(workbook.ELECTRIC_HEADERS)
        headers = workbook.ELECTRIC_HEADERS
        self.assertEqual(headers[col['READING_AFTER']], 'เลขที่อ่านครั้งหลัง')
        self.assertEqual(headers[col['PHASE']].startswith('กรอกระบบไฟฟ้า'), True)
        self.assertEqual(headers[col['AMOUNT']], 'จำนวนเงินที่ต้องชำระ')
        new = {headers.index(h) for h in headers if 'แสดงเท่านั้น' in h}
        self.assertFalse(new & set(col.values()))

    def test_document_type_from_reading_snapshot_first(self):
        doc_col = next(i for i, h in enumerate(workbook.ELECTRIC_HEADERS) if h.startswith('Document Type')) + 1
        # มิเตอร์ย้ายไปยั่งยืนแล้ว แต่รอบนี้บันทึกไว้เป็น DR -> ไฟล์ต้องคง DR / ยังไม่มีค่าในแถว -> ใช้หน่วยงานมิเตอร์
        ws = self.sheet(meter_row(_seq=1, Owner_unit='SUS', Rd_doc_type='DR'),
                        meter_row(_seq=2, Owner_unit='SUS'))
        self.assertEqual(ws.cell(row=2, column=doc_col).value, 'DR')
        self.assertEqual(ws.cell(row=3, column=doc_col).value, '61')


class FillBeforeTests(NoDbTestCase):
    """รอบว่าง = เติมเลขก่อนจากเลขหลังรอบล่าสุด (ผู้ใช้สั่ง 2026-12-25)"""
    def prepare(self, *rows, history=None):
        with mock.patch.object(services, 'fetch_contracts_for_download', return_value=list(rows)), \
                mock.patch.object(services, 'fetch_reading_history', return_value=history or {}) as fetched:
            return download_view._prepare_rows(9, 2570, 1), fetched

    def test_empty_period_gets_last_after(self):
        empty = {'Contract_read_number_before': None, 'Contract_read_number_after': None}
        rows, fetched = self.prepare(
            meter_row(Meter_id=10, Meter_no='W1', **empty), meter_row(Meter_id=11, Meter_no='W2', **empty),
            history={10: {'last_after': 625, 'last_period': (12, 2569)}})
        self.assertEqual([r['Contract_read_number_before'] for r in rows], [625, None])   # มิเตอร์ใหม่ไม่มีประวัติ
        self.assertIsNone(rows[0]['Contract_read_number_after'])
        self.assertEqual(fetched.call_args.args, ([10, 11], 2570, 1))
        merged = workbook.merge_water_electric(rows, [])
        self.assertEqual(merged[0]['issues'], ['น้ำยังไม่มีเลขอ่าน'])     # ยังนับว่าไม่ครบ

    def test_reading_kept_under_duplicate_registration_is_found(self):
        empty = {'Contract_read_number_before': None, 'Contract_read_number_after': None}
        rows, _ = self.prepare(meter_row(Meter_id=2, **empty), meter_row(Meter_id=1040, **empty),
                               history={1040: {'last_after': 18450, 'last_period': (11, 2569)}})
        self.assertEqual([(r['Meter_id'], r['Contract_read_number_before']) for r in rows], [(2, 18450)])

    def test_new_tenant_continues_from_old_tenant_of_same_period(self):
        empty = {'Contract_read_number_before': None, 'Contract_read_number_after': None}
        old = {'Contract_read_number_before': 625, 'Contract_read_number_after': 640}
        history = {10: {'last_after': 625, 'last_period': (12, 2569)}}
        rows, _ = self.prepare(meter_row(Contract_id=7, **old), meter_row(Contract_id=9, **empty), history=history)
        self.assertEqual([r['Contract_read_number_before'] for r in rows], [625, 640])
        # ทั้งสองสัญญายังว่าง = ได้เลขรอบก่อนทั้งคู่ และเลขของคนใหม่ไม่ย้อนไปเป็นเลขก่อนของคนเก่า
        rows, _ = self.prepare(meter_row(Contract_id=7, **empty), meter_row(Contract_id=9, **empty), history=history)
        self.assertEqual([r['Contract_read_number_before'] for r in rows], [625, 625])
        rows, _ = self.prepare(meter_row(Contract_id=7, **empty), meter_row(Contract_id=9, **old), history=history)
        self.assertEqual([r['Contract_read_number_before'] for r in rows], [625, 625])

    def test_saved_readings_are_untouched(self):
        rows, fetched = self.prepare(
            meter_row(), meter_row(Meter_id=11, Meter_no='W2', Contract_read_number_before=None))
        fetched.assert_not_called()
        self.assertEqual([r['Contract_read_number_before'] for r in rows], [1200, None])


class DownloadExcelErrorTests(NoDbTestCase):
    def test_nothing_selected_keeps_table_of_same_period(self):
        with mock.patch.object(services, 'fetch_contracts_for_download', return_value=[meter_row()]):
            resp = download_view.download_excel(
                make_request('/download/excel/', 'post', {'month': '11', 'year': '2569'}))
        html = resp.content.decode()
        self.assertEqual(resp.status_code, 200)
        self.assertIn('ยังไม่ได้เลือกรายการ', html)
        self.assertIn('id="rowsBody"', html)
        self.assertIn('พฤศจิกายน 2569', html)

    def test_bad_period_shows_no_table(self):
        with mock.patch.object(services, 'fetch_contracts_for_download') as fetched:
            resp = download_view.download_excel(
                make_request('/download/excel/', 'post', {'month': '13', 'year': '2569', 'selected_rows': ['x']}))
        fetched.assert_not_called()
        self.assertNotIn('id="rowsBody"', resp.content.decode())


class DownloadCalcSheetTests(NoDbTestCase):
    """ชีทคำนวณค่าไฟ+น้ำ -- สูตรอ้างแถวในชีทน้ำ/ไฟถูกแถว และรวมค่าสูญเสีย/CT/ราคาของมิเตอร์"""

    def sheet(self, water, electric):
        from openpyxl import Workbook
        ws = Workbook().active
        workbook._write_calc_sheet(ws, water, electric, 'น้ำ', 'ไฟ', 'พฤษภาคม 2569')
        return ws

    def test_pairs_shop_rows_and_points_at_source_rows(self):
        water = [meter_row(_slot=1, SubArea_id='B1'), meter_row(_slot=1)]
        ws = self.sheet(water, [meter_row(_slot=1, Meter_id=20)])
        self.assertEqual([ws['A4'].value, ws['A5'].value, ws['A6'].value], ['A10/C1', 'B1/C1', 'รวม'])
        after = "'น้ำ'!R3"      # A10 อยู่แถว 3 ของชีทน้ำ
        self.assertEqual(workbook.WATER_HEADERS[17], 'เลขที่อ่านครั้งหลัง')
        self.assertEqual(ws['G4'].value, f'=IF({after}="","",{after})')
        self.assertEqual(ws['H4'].value, '=IF(COUNT(D4:E4)<2,"",IF(E4<D4,"ตรวจเลข",E4-D4))')
        self.assertEqual(ws['J4'].value, '=IF(ISNUMBER(H4),ROUND(H4*6.00,2),"")')
        self.assertEqual(ws['K4'].value, '=IF(ISNUMBER(I4),ROUND(I4*20.00,2),"")')
        self.assertIsNone(ws['H5'].value)     # ร้านที่มีแต่มิเตอร์น้ำ
        self.assertEqual(ws['L6'].value, '=SUM(L4:L5)')

    def test_loss_ct_and_meter_price_are_in_the_formula(self):
        ws = self.sheet([], [meter_row(_slot=1, Ct_flag=True, Ct_primary=800, Loss_pct=Decimal('2.00'),
                                       Unit_price=Decimal('5.50'))])
        self.assertIn('ROUND((E4-D4+ROUND((E4-D4)*2.00/100,2))*160.00,2)', ws['H4'].value)
        self.assertIn('*5.50', ws['J4'].value)
        self.assertEqual(ws['M4'].value, 'ค่าสูญเสีย 2%, CT ×160 (800/5)')

    def test_meter_registered_twice_stays_on_one_shop_row(self):
        ws = self.sheet([meter_row(_slot=1)], [
            meter_row(_slot=1, Meter_id=2, Meter_no='E1', Contract_read_number_before=None, Contract_read_number_after=None),
            meter_row(_slot=2, Meter_id=40, Meter_no='E1')])
        self.assertEqual(ws['A5'].value, 'รวม')
        self.assertIn("'ไฟ'!W3", ws['E4'].value)   # แถวที่มีเลขอ่านจริงในชีทไฟ
        self.assertEqual(workbook.ELECTRIC_HEADERS[22], 'เลขที่อ่านครั้งหลัง')

    def test_text_from_database_is_never_a_formula(self):
        ws = self.sheet([meter_row(_slot=1, CompanyName='=1+1')], [])
        self.assertEqual(ws['B4'].data_type, 's')


class DownloadMonthLabelTests(NoDbTestCase):
    def test_month_is_shown_and_import_still_reads_the_sheets(self):
        import io
        from openpyxl import load_workbook
        from meters.services.excel_import import build_column_map, find_contract_sheet
        for month, short in ((5, 'พ.ค.'), (6, 'มิ.ย.')):
            with mock.patch.object(services, 'fetch_contracts_for_download', return_value=[meter_row()]):
                resp = download_view.download_excel(make_request(
                    '/download/excel/', 'post', {'year': '2569', 'month': str(month), 'selected_rows': ['1|A10|1']}))
            wb = load_workbook(io.BytesIO(resp.content))
            for keyword in ('น้ำ', 'ไฟ'):
                name = find_contract_sheet(wb.sheetnames, keyword)
                self.assertTrue(name.endswith(short))
                headers = [c.value for c in wb[name][1]]
                self.assertEqual(headers[build_column_map(headers)['READING_AFTER']], f'เลขที่อ่านครั้งหลัง {short} 2569')
                self.assertIn(f"'{name}'!", wb['คำนวณค่าไฟ+น้ำ']['G4' if keyword == 'น้ำ' else 'E4'].value)
