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
        rows = download_view._merge_water_electric(
            [meter_row(Contract_read_number_after=None, _slot=1)],
            [meter_row(Meter_id=20, Contract_Installment_amt=None, _slot=1)],
        )
        self.assertEqual(rows[0]['issues'], ['น้ำยังไม่มีเลขอ่าน', 'ไฟยังไม่มียอดเงิน'])

    def test_zero_reading_and_amount_count_as_complete(self):
        rows = download_view._merge_water_electric(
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
        rows = download_view._merge_water_electric(
            [meter_row(_slot=1)], [meter_row(Meter_id=20, Contract_Installment_amt=Decimal('552.50'), _slot=1)])
        self.assertEqual(rows[0]['row_total'], Decimal('1858.50'))
        rows = download_view._merge_water_electric(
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
        download_view._write_electric_sheet(ws, [meter_row(_seq=1, Owner_unit='SUS'),
                                                 meter_row(_seq=2, Owner_unit=None)])
        col = download_view.ELECTRIC_HEADERS.index('Document Type ส่วนพัฒนากายภาพ = DR, ส่วนพัฒนาความยั่งยืน = 61') + 1
        self.assertEqual([ws.cell(row=i, column=col).value for i in (2, 3)], ['61', 'DR'])


class DownloadCtLossColumnTests(NoDbTestCase):
    """คอลัมน์ CT / ตัวคูณ / ค่าสูญเสีย ในไฟล์ค่าไฟ -- แสดงให้ตรวจ หน้านำเข้าต้องไม่อ่าน"""

    def sheet(self, *rows):
        from openpyxl import Workbook
        ws = Workbook().active
        download_view._write_electric_sheet(ws, list(rows))
        return ws

    def values(self, ws, row):
        start = download_view.ELECTRIC_HEADERS.index('อัตรา CT (แสดงเท่านั้น)') + 1
        return [ws.cell(row=row, column=start + i).value for i in range(3)]

    def test_reading_snapshot_wins_over_meter_master(self):
        ws = self.sheet(
            meter_row(_seq=1, Rd_ct_multiplier=Decimal('160.00'), Rd_loss_pct=Decimal('2.00'),
                      Ct_flag=True, Ct_primary=400, Loss_pct=Decimal('5.00')),
            meter_row(_seq=2, Ct_flag=True, Ct_primary=800, Loss_pct=Decimal('2.00')),
            meter_row(_seq=3, Ct_flag=False, Ct_primary=None, Loss_pct=None),
        )
        self.assertEqual(self.values(ws, 2), ['800/5', Decimal('160.00'), Decimal('2.00')])
        self.assertEqual(self.values(ws, 3), ['800/5', Decimal('160.00'), Decimal('2.00')])
        self.assertEqual(self.values(ws, 4), ['ไม่มี CT', Decimal('1.00'), Decimal('0.00')])

    def test_row_lengths_match_headers(self):
        ws = self.sheet(meter_row(_seq=1))
        self.assertEqual(ws.max_column, len(download_view.ELECTRIC_HEADERS))

    def test_import_still_maps_columns_by_name_and_ignores_new_ones(self):
        from meters.services.excel_import import build_column_map
        col = build_column_map(download_view.ELECTRIC_HEADERS)
        headers = download_view.ELECTRIC_HEADERS
        self.assertEqual(headers[col['READING_AFTER']], 'เลขที่อ่านครั้งหลัง')
        self.assertEqual(headers[col['PHASE']].startswith('กรอกระบบไฟฟ้า'), True)
        self.assertEqual(headers[col['AMOUNT']], 'จำนวนเงินที่ต้องชำระ')
        new = {headers.index(h) for h in headers if 'แสดงเท่านั้น' in h}
        self.assertFalse(new & set(col.values()))

    def test_document_type_from_reading_snapshot_first(self):
        doc_col = next(i for i, h in enumerate(download_view.ELECTRIC_HEADERS) if h.startswith('Document Type')) + 1
        # มิเตอร์ย้ายไปยั่งยืนแล้ว แต่รอบนี้บันทึกไว้เป็น DR -> ไฟล์ต้องคง DR / ยังไม่มีค่าในแถว -> ใช้หน่วยงานมิเตอร์
        ws = self.sheet(meter_row(_seq=1, Owner_unit='SUS', Rd_doc_type='DR'),
                        meter_row(_seq=2, Owner_unit='SUS'))
        self.assertEqual(ws.cell(row=2, column=doc_col).value, 'DR')
        self.assertEqual(ws.cell(row=3, column=doc_col).value, '61')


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
