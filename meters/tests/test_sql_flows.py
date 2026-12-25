"""หน้า /admin/sql/ คำสั่ง SQL ของระบบ -- ผู้ดูแลระบบหน่วยงาน 5029 เท่านั้น (ไม่แตะ SQL Server)"""
import json
from datetime import datetime
from unittest import mock

from django.http import HttpResponse
from django.test import override_settings
import pyodbc

from meters import permission_middleware
from meters.services import sql_catalog
from meters.views import sql_flows, sql_object_code

from .helpers import NoDbTestCase, fake_connection
from .test_view_as import ADMIN_GROUPS, ADMIN_ID, STAFF_GROUPS, make_request


CODE_URL = '/admin/sql/code/sp_Contract_Meter_Save/'


def sql_request(groups=ADMIN_GROUPS, dept='5029', url='/admin/sql/'):
    req = make_request(url, groups=groups)
    req.session['cms_dept_code'] = dept
    return req


@override_settings(CMS_ADMIN_GROUP_IDS=[ADMIN_ID], CMS_ANNOUNCE_DEPT_CODES=['5029'])
class SqlFlowsPageTests(NoDbTestCase):
    def test_only_admin_in_the_department(self):
        mw = permission_middleware.CMSMenuPermissionMiddleware(lambda r: HttpResponse())
        self.assertIsNone(mw.process_view(sql_request(), None, (), {}))
        self.assertIsNone(mw.process_view(sql_request(url=CODE_URL), None, (), {}))
        for req in (sql_request(dept='5024', url=CODE_URL), sql_request(dept='5024'), sql_request(dept=''), sql_request(groups=STAFF_GROUPS)):
            self.assertEqual(mw.process_view(req, None, (), {}).status_code, 404)

    def test_menu_link_only_for_the_department(self):
        self.assertIn('href="/admin/sql/"', sql_flows(sql_request()).content.decode())
        self.assertNotIn('href="/admin/sql/"', sql_flows(sql_request(dept='5024')).content.decode())

    def test_page_shows_sql_from_the_code(self):
        body = sql_flows(sql_request()).content.decode()
        self.assertIn('EXEC dbo.sp_Contract_Meter_Reading_Save', body)
        self.assertIn('อัปโหลด Excel เลขอ่านมิเตอร์', body)
        self.assertNotIn('{{', body)


class SqlObjectCodeTests(NoDbTestCase):
    def get(self, name, handler=None, error=None):
        conn, cursor = fake_connection(handler)
        with mock.patch('meters.services.sql_catalog.get_db_connection', return_value=conn, side_effect=error) as db:
            return sql_object_code(sql_request(url=CODE_URL), name), db, cursor

    def test_returns_code_of_a_listed_procedure(self):
        row = ('CREATE PROCEDURE x AS SELECT 1', datetime(2026, 12, 25, 9, 30))
        resp, _db, cursor = self.get('sp_6000_Contract_F22_3', lambda sql, params: row)
        self.assertEqual(json.loads(resp.content)['code'], row[0])
        self.assertEqual(cursor.executed[0][1], ('dbo.sp_6000_Contract_F22_3',))

    def test_unlisted_name_never_reaches_the_database(self):
        for name in ('SP_qr_4003_check_authenticate_log_in', 'Contract_hrd_tr', "x'; DROP TABLE y--"):
            resp, db, _cursor = self.get(name)
            self.assertEqual(resp.status_code, 404)
            db.assert_not_called()

    def test_no_right_to_read_and_database_error(self):
        resp, _db, _cursor = self.get('sp_Contract_Meter_Save', lambda sql, params: (None, datetime(2026, 1, 1)))
        self.assertIn('VIEW DEFINITION', json.loads(resp.content)['error'])
        with self.assertLogs('meters.views.sql_flows', 'ERROR'):
            resp, _db, _cursor = self.get('sp_Contract_Meter_Save', error=pyodbc.Error('08001', 'secret-host'))
        self.assertEqual(resp.status_code, 503)
        self.assertNotIn('secret-host', resp.content.decode())


class SqlCatalogTests(NoDbTestCase):
    def test_every_function_with_sql_belongs_to_a_flow(self):
        listed = [key for _title, _path, steps in sql_catalog.FLOWS for key, _label in steps]
        self.assertEqual(sorted(listed), sorted(sql_catalog.read_functions()),
                         'เพิ่ม/ลบฟังก์ชันใน FLOWS (services/sql_catalog.py) ให้ตรงกับโค้ด')

    def test_read_and_write_labels(self):
        steps = {s['source']: s for f in sql_catalog.sql_flows() for s in f['steps'] if 'source' in s}
        for key in ('meter_import.sp_meter_save', 'meter_import.sp_bind_to_contract', 'dishwash.save_dishwash_month',
                    'space_profile._close_space_period', 'termination.close_meter_billing',
                    'termination.set_installment_selection', 'group_permissions.save_permission_changes',
                    'activity_log.add_activity_log', 'billing.apply_reading_billing'):
            self.assertTrue(steps[key]['writes'], key)
        for key, step in steps.items():
            if key.split('.')[1].startswith(('fetch_', 'find_', 'count_', 'list_', 'search_')):
                self.assertFalse(step['writes'], key)

    def test_read_statements_can_be_pasted_into_sql_server(self):
        steps = {s['source']: s for f in sql_catalog.sql_flows() for s in f['steps'] if 'source' in s}
        find = steps['excel_import.find_subarea']['statements'][0]
        self.assertIn('DECLARE @Location_id nvarchar(100) = NULL', find)
        self.assertIn('LTRIM(RTRIM(@SubArea_id))', find)
        for key, step in steps.items():
            for text in step['statements']:
                if text.startswith('-- ห้ามรันเอง'):
                    continue
                code = sql_catalog._PLACEHOLDER.sub(lambda m: m.group() if m.group() == '?' else '', text)
                self.assertNotIn('?', code, key)
                self.assertNotIn('{', code, key)

    def test_write_statements_keep_placeholders_and_warn(self):
        steps = {s['source']: s for f in sql_catalog.sql_flows() for s in f['steps'] if 'source' in s}
        for key in ('meter_import.sp_meter_save', 'space_profile._lock'):
            self.assertTrue(steps[key]['statements'][0].startswith('-- ห้ามรันเอง'), key)
            self.assertNotIn('DECLARE @Meter_id', steps[key]['statements'][0])

    def test_human_readable_summaries_are_not_shown_as_sql(self):
        for step in (s for f in sql_catalog.sql_flows() for s in f['steps']):
            for text in step.get('statements', []):
                self.assertNotIn('={', text, step['source'])
