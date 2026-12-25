"""กรองข้อมูลมิเตอร์ตามหน่วยงานของผู้ใช้ (ผู้ใช้สั่ง 2026-12-14: กายภาพ 5024 / ยั่งยืน 5025)"""
from decimal import Decimal
from unittest import mock

from django.test import override_settings

from meters import permissions
from meters.services import billing, excel_import, meter_import
from meters.services import meters as meter_service
from meters.views import download as download_view

from .helpers import NoDbTestCase, fake_connection
from .test_excel_import import HEADERS, make_workbook
from .test_meter_import import db_handler, staged_row

UNITS = {'PHY': ['5024'], 'SUS': ['5025']}


@override_settings(CMS_OWNER_DEPT_CODES=UNITS)
class OwnerScopeTests(NoDbTestCase):
    def test_scope_by_dept_and_admin(self):
        self.assertEqual(permissions.owner_scope({'cms_dept_code': '5025'}), {'SUS'})
        self.assertEqual(permissions.owner_scope({'cms_dept_code': '9999'}), set())
        with mock.patch.object(permissions, 'is_cms_admin', return_value=True):
            self.assertIsNone(permissions.owner_scope({}))

    def test_filter_sql(self):
        self.assertEqual(billing.owner_filter_sql('m.Owner_unit', None), ('', []))
        self.assertEqual(billing.owner_filter_sql('m.Owner_unit', set()), (' AND 1 = 0', []))
        sql, params = billing.owner_filter_sql('m.Owner_unit', {'SUS'})
        self.assertIn("ISNULL(m.Owner_unit, '')", sql)     # ค่าว่าง = กายภาพ
        self.assertTrue(sql.endswith('IN (?)'))
        self.assertEqual(params, ['SUS'])

    def test_fetch_meters_and_stats_pass_filter(self):
        conn, cursor = fake_connection(lambda sql, params: [])
        cursor.description = []
        with mock.patch.object(meter_service, 'get_db_connection', return_value=conn):
            meter_service.fetch_meters(owner_units={'SUS'})
            meter_service.fetch_dashboard_stats({'SUS'})
        (list_sql, list_params), (stats_sql, stats_params) = cursor.executed
        self.assertIn('IN (?)', list_sql)
        self.assertEqual(list_params[0], 'SUS')
        self.assertEqual(stats_params, ('SUS',) * 4)

    def test_subareas_hide_mixed_units(self):
        conn, cursor = fake_connection(lambda sql, params: [])
        cursor.description = []
        with mock.patch.object(meter_service, 'get_db_connection', return_value=conn):
            meter_service.fetch_subareas(owner_units={'PHY'})
        sql, params = cursor.executed[0]
        self.assertIn('HAVING SUM(CASE WHEN', sql)
        self.assertEqual(params, ('PHY',))

    def test_subarea_detail_none_when_other_unit_inside(self):
        meters = [{'Meter_id': 1, 'Meter_type_cd': 9, 'Owner_unit': None},
                  {'Meter_id': 2, 'Meter_type_cd': 8, 'Owner_unit': 'SUS'}]
        with mock.patch.object(meter_service, 'get_db_connection') as get_conn:
            cursor = get_conn.return_value.cursor.return_value
            cursor.fetchone.return_value = ('L1', 'A1', 'S1', 'n', 'a', 'l')
            cursor.fetchall.return_value = [tuple(m.values()) for m in meters]
            cursor.description = [(c,) for c in meters[0]]
            # description ของ query แรกเป็นคอลัมน์มิเตอร์ด้วย -- ไม่สนเพราะทดสอบแค่ผลกรอง
            self.assertIsNone(meter_service.fetch_subarea_meters('S1', {'PHY'}))
            self.assertIsNotNone(meter_service.fetch_subarea_meters('S1', {'PHY', 'SUS'}))

    def test_download_rows_filtered(self):
        rows = [{'Contract_id': 1, 'SubArea_id': 'S1', 'Meter_no': 'E1', 'Owner_unit': None},
                {'Contract_id': 1, 'SubArea_id': 'S1', 'Meter_no': 'E2', 'Owner_unit': 'SUS'}]
        for r in rows:
            r.update(Contract_read_number_before=1, Contract_read_number_after=2)
        with mock.patch.object(download_view.services, 'fetch_contracts_for_download', return_value=rows):
            out = download_view._prepare_rows(8, 2569, 11, {'SUS'})
        self.assertEqual([r['Meter_no'] for r in out], ['E2'])
        self.assertEqual(out[0]['_seq'], 1)


class ImportOwnerTests(NoDbTestCase):
    ROW = [[2569, 12, 'C1', 'A1', 'S1', 1, 'M1', 20, 10]]

    def parse(self, registered, owner_units):
        with mock.patch.object(excel_import, 'find_subarea', return_value=('L1', 'A1', 'S1', 'n')), \
                mock.patch.object(excel_import, 'find_contract_by_code', return_value=(99, 'C1')), \
                mock.patch.object(excel_import, 'find_registered_meter', return_value=registered):
            return excel_import.parse_excel_staged(make_workbook(self.ROW), owner_units)['rows'][0]

    def test_other_unit_meter_row_is_skipped_with_reason(self):
        row = self.parse((7, 'PHY', None), {'SUS'})
        self.assertEqual(row['status'], 'skip')
        self.assertIn('ส่วนพัฒนากายภาพ', row['message'])

    def test_own_unit_meter_updates(self):
        self.assertEqual(self.parse((7, 'SUS', None), {'SUS'})['status'], 'duplicate')
        self.assertEqual(self.parse((7, 'PHY', None), None)['status'], 'duplicate')   # ผู้ดูแลระบบ

    def test_new_meter_gets_user_unit(self):
        row = self.parse(None, {'SUS'})
        self.assertEqual((row['status'], row['owner_unit']), ('ok', 'SUS'))
        self.assertNotIn('owner_unit', self.parse(None, None))
        self.assertEqual(self.parse(None, set())['status'], 'skip')

    def test_commit_sets_owner_of_new_meter(self):
        conn, cursor = fake_connection(db_handler())
        with mock.patch.object(meter_import, 'get_db_connection', return_value=conn):
            meter_import.commit_staged_rows([staged_row(1, owner_unit='SUS')], 'tester',
                                            billing_month=11, billing_year_be=2569)
        updates = [p for sql, p in cursor.executed if 'SET Owner_unit' in sql]
        self.assertEqual(updates, [('SUS', Decimal('2.00'), 555)])


class ImportDocTypeTests(NoDbTestCase):
    """Document Type ในไฟล์ (DR = กายภาพ, 61 = ยั่งยืน) กำหนดหน่วยงานของมิเตอร์ใหม่"""

    def parse(self, doc_type, owner_units, registered=None):
        row = [2569, 12, 'C1', 'A1', 'S1', 1, 'M1', 20, 10, doc_type]
        with mock.patch.object(excel_import, 'find_subarea', return_value=('L1', 'A1', 'S1', 'n')), \
                mock.patch.object(excel_import, 'find_contract_by_code', return_value=(99, 'C1')), \
                mock.patch.object(excel_import, 'find_registered_meter', return_value=registered):
            wb = make_workbook([row], headers=HEADERS + ['Document Type \nส่วนพัฒนากายภาพ = DR'])
            return excel_import.parse_excel_staged(wb, owner_units)['rows'][0]

    def test_admin_file_sets_unit_per_row(self):
        self.assertEqual(self.parse(61, None)['owner_unit'], 'SUS')
        self.assertEqual(self.parse('DR', None)['owner_unit'], 'PHY')
        self.assertNotIn('owner_unit', self.parse('', None))          # ไม่ระบุ = เหมือนเดิม

    def test_other_unit_doc_type_is_skipped(self):
        row = self.parse('61', {'PHY'})
        self.assertEqual(row['status'], 'skip')
        self.assertIn('Document Type 61', row['message'])
        self.assertEqual(self.parse('DR', {'PHY'})['owner_unit'], 'PHY')

    def test_registered_meter_keeps_db_owner(self):
        row = self.parse('61', {'PHY'}, registered=(7, 'PHY', None))
        self.assertEqual(row['status'], 'duplicate')
        self.assertNotIn('owner_unit', row)


@override_settings(CMS_OWNER_DEPT_CODES=UNITS)
class OwnerScopeNoteTests(NoDbTestCase):
    """รายการว่างต้องบอกว่ากรองตามหน่วยงาน -- ไม่งั้นผู้ใช้คิดว่าข้อมูลหาย"""

    def test_note_text(self):
        from meters.context_processors import _owner_scope_note
        self.assertEqual(_owner_scope_note({'cms_dept_code': '5025'}), 'แสดงเฉพาะมิเตอร์ของส่วนพัฒนาความยั่งยืน')
        self.assertIn('ติดต่อผู้ดูแลระบบ', _owner_scope_note({'cms_dept_code': '9999'}))
        with mock.patch.object(permissions, 'is_cms_admin', return_value=True):
            self.assertEqual(_owner_scope_note({}), '')

    def test_partial_renders_note(self):
        from django.template.loader import render_to_string
        html = render_to_string('meters/partials/owner_scope_note.html', {'cms_owner_scope_note': 'แสดงเฉพาะ X'})
        self.assertIn('data-owner-scope-note', html)
        self.assertEqual(render_to_string('meters/partials/owner_scope_note.html', {}).strip().startswith('<p'), False)


@override_settings(CMS_OWNER_DEPT_CODES=UNITS)
class OwnerBadgeTests(NoDbTestCase):
    """ป้ายหน่วยงานรายมิเตอร์: แสดงเฉพาะคนที่เห็นหลายหน่วยงาน และค่าว่างถือเป็นกายภาพ"""

    def test_multi_unit_only_for_admin_or_both_units(self):
        from meters.context_processors import _multi_unit
        self.assertFalse(_multi_unit({'cms_dept_code': '5024'}))
        with mock.patch.object(permissions, 'is_cms_admin', return_value=True):
            self.assertTrue(_multi_unit({}))

    def test_badge_label(self):
        from django.template.loader import render_to_string
        render = lambda u: render_to_string('meters/partials/owner_unit_badge.html', {'unit': u})
        self.assertIn('ยั่งยืน', render('SUS'))
        self.assertIn('ยั่งยืน', render(' sus '))
        self.assertIn('กายภาพ', render(''))
        self.assertIn('กายภาพ', render(None))


class PageIconTests(NoDbTestCase):
    """ไอคอนข้าง h1 ใช้ไอคอนเดียวกับเมนู -- หน้าที่ไม่มีเมนูต้องไม่แสดงกล่องว่าง"""

    def _render(self, url_name):
        from types import SimpleNamespace
        from django.template.loader import render_to_string
        request = SimpleNamespace(resolver_match=SimpleNamespace(url_name=url_name))
        return render_to_string('meters/partials/page_icon.html', {'request': request})

    def test_menu_page_has_icon(self):
        for name in ('meter_list', 'step3', 'invoice_print', 'system_settings', 'help'):
            self.assertIn('<svg', self._render(name), name)

    def test_non_menu_page_has_none(self):
        self.assertNotIn('<span', self._render('view_as'))
