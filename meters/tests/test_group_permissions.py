"""หน้า "สิทธิ์เมนูตามกลุ่ม" ของผู้ดูแลระบบ -- SQL Server mock ทั้งหมด"""
import importlib
from unittest import mock

from django.http import HttpResponse, HttpResponseRedirect
from django.test import override_settings

from meters import log_middleware, permission_middleware
from meters.services import activity_log
from meters.services import group_permissions as service

from .helpers import NoDbTestCase, fake_connection
from .test_ct import make_request

view_module = importlib.import_module('meters.views.group_permissions')

ADMIN = '9B148353-6383-40D7-B3B8-F04FC8C5A4C5'
UTIL = '32730CD6-12E6-4228-97D3-B0F999AD9728'
TREE = [(83, 0), (84, 1), (85, 1), (97, 1), (88, 2)]   # หลัก, จัดการมิเตอร์, อัปโหลด, กลุ่มแดชบอร์ด, แดชบอร์ด


class SaveServiceTests(NoDbTestCase):
    def run_save(self, changes, existing=(), active_groups=(UTIL,)):
        def handler(sql, params):
            if 'SELECT menuId, depth FROM cms_tree' in sql:
                return list(TREE)
            if 'FROM dbo.SysGroup WHERE IsActive = 1' in sql:
                return [(g,) for g in active_groups]
            if 'UPDLOCK' in sql:
                return list(existing)
            return None
        conn, cursor = fake_connection(handler)
        with mock.patch.object(service, 'get_db_connection', return_value=conn):
            result = service.save_permission_changes(changes, 'kasint')
        return result, cursor, conn

    def writes(self, cursor):
        return [(sql.split()[0], params) for sql, params in cursor.executed
                if sql.lstrip().startswith(('INSERT', 'UPDATE'))]

    def test_grant_new_menu_inserts_row_and_root(self):
        result, cursor, conn = self.run_save([{'group_id': UTIL.lower(), 'menu_id': 84, 'grant': True}])
        self.assertEqual(result, [{'group_id': UTIL, 'menu_id': 84, 'grant': True}])
        self.assertEqual(self.writes(cursor), [('INSERT', (UTIL, 84, 'kasint')), ('INSERT', (UTIL, 83, 'kasint'))])
        conn.commit.assert_called_once()

    def test_regrant_reopens_row_and_skips_active_root(self):
        result, cursor, _ = self.run_save([{'group_id': UTIL, 'menu_id': 84, 'grant': True}],
                                          existing=[(UTIL, 84, False), (UTIL, 83, True)])
        self.assertEqual(len(result), 1)
        self.assertEqual(self.writes(cursor), [('UPDATE', (1, UTIL, 84))])

    def test_revoke_sets_inactive_never_deletes(self):
        _, cursor, _ = self.run_save([{'group_id': UTIL, 'menu_id': 85, 'grant': False}],
                                     existing=[(UTIL, 85, True), (UTIL, 84, True), (UTIL, 83, True)])
        self.assertEqual(self.writes(cursor), [('UPDATE', (0, UTIL, 85))])   # ยังเหลือ 84 เมนูหลักคงเปิด
        self.assertFalse(any('DELETE' in sql for sql, _ in cursor.executed))

    def test_revoking_last_cms_menu_closes_root(self):
        # 500 = เมนูระบบอื่นของ K2 ที่กลุ่มนี้มีอยู่ -- ไม่นับ และไม่ถูกแตะ
        _, cursor, _ = self.run_save([{'group_id': UTIL, 'menu_id': 85, 'grant': False}],
                                     existing=[(UTIL, 85, True), (UTIL, 83, True), (UTIL, 500, True)])
        self.assertEqual(self.writes(cursor), [('UPDATE', (0, UTIL, 85)), ('UPDATE', (0, UTIL, 83))])

    def test_unchanged_cell_writes_nothing(self):
        result, cursor, _ = self.run_save([{'group_id': UTIL, 'menu_id': 85, 'grant': True}],
                                          existing=[(UTIL, 85, True)])
        self.assertEqual((result, self.writes(cursor)), ([], []))

    def test_non_cms_menu_and_root_are_rejected(self):
        for menu_id in (999, 83):
            with self.subTest(menu=menu_id):
                conn, _ = fake_connection(lambda sql, params: list(TREE) if 'cms_tree' in sql else [(UTIL,)])
                with mock.patch.object(service, 'get_db_connection', return_value=conn):
                    with self.assertRaises(ValueError):
                        service.save_permission_changes([{'group_id': UTIL, 'menu_id': menu_id, 'grant': True}], 'u')
                conn.rollback.assert_called_once()
                conn.commit.assert_not_called()

    def test_inactive_group_is_rejected(self):
        with self.assertRaises(ValueError):
            self.run_save([{'group_id': UTIL, 'menu_id': 84, 'grant': True}], active_groups=())

    def test_bad_group_id_rejected_before_db(self):
        with mock.patch.object(service, 'get_db_connection') as conn:
            with self.assertRaises(ValueError):
                service.save_permission_changes([{'group_id': "x' OR 1=1", 'menu_id': 84, 'grant': True}], 'u')
        conn.assert_not_called()


MATRIX = {
    'root_id': 83,
    'menus': [{'id': 84, 'key': 'meter_management', 'name': 'จัดการมิเตอร์', 'parent_id': 83, 'order': 1, 'depth': 1},
              {'id': 85, 'key': 'excel_upload', 'name': 'อัปโหลด', 'parent_id': 83, 'order': 2, 'depth': 1},
              {'id': 97, 'key': 'dashboard_group', 'name': 'แดชบอร์ด', 'parent_id': 83, 'order': 5, 'depth': 1},
              {'id': 88, 'key': 'dashboard_view', 'name': 'แดชบอร์ด', 'parent_id': 97, 'order': 1, 'depth': 2}],
    'groups': [{'id': UTIL, 'name': 'ค่าสาธารณูปโภค', 'members': 4},
               {'id': ADMIN, 'name': 'ผู้ดูแลระบบ ( Admin )', 'members': 15}],
    'grants': {(ADMIN, 84), (ADMIN, 85), (ADMIN, 97), (ADMIN, 88), (UTIL, 85), (UTIL, 88)},
}
ACTIVE = [{'id': ADMIN, 'name': 'ผู้ดูแลระบบ ( Admin )', 'members': 15},
          {'id': UTIL, 'name': 'ค่าสาธารณูปโภค', 'members': 4},
          {'id': '5C8F2016-ED3C-4E31-8633-CD8984FD7DCB', 'name': 'Cashier ID Approve ส่วนการคลัง', 'members': 1}]


@override_settings(CMS_ADMIN_GROUP_IDS=[ADMIN])
class PageTests(NoDbTestCase):
    def call(self, req, save=None):
        with mock.patch.object(service, 'fetch_permission_matrix', side_effect=lambda: {
                **MATRIX, 'groups': [dict(g) for g in MATRIX['groups']], 'menus': [dict(m) for m in MATRIX['menus']]}), \
                mock.patch.object(service, 'fetch_active_groups', return_value=ACTIVE), \
                mock.patch.object(service, 'save_permission_changes', **(save or {'side_effect': lambda c, u: c})) as saver:
            return view_module.group_permissions(req), saver

    def test_grid_in_sidebar_order_admin_first_and_parent_warning(self):
        body = self.call(make_request('get', '/admin/permissions/'))[0].content.decode()
        self.assertLess(body.index('ผู้ดูแลระบบ ( Admin )'), body.index('ค่าสาธารณูปโภค</div>'))
        self.assertLess(body.index('แดชบอร์ด (กลุ่มเมนู)'), body.index('จัดการมิเตอร์'))
        self.assertIn(f'value="{UTIL}|88" checked', body)
        self.assertIn('ยังไม่มีสิทธิ์ แดชบอร์ด (กลุ่มเมนู)', body)   # UTIL มี 88 แต่ไม่มี 97
        self.assertIn('Cashier ID Approve', body)                       # อยู่ในตัวเลือกเพิ่มกลุ่ม ไม่ใช่คอลัมน์
        self.assertNotIn('5C8F2016-ED3C-4E31-8633-CD8984FD7DCB|', body)

    def test_add_group_column(self):
        body = self.call(make_request('get', '/admin/permissions/?add=5C8F2016-ED3C-4E31-8633-CD8984FD7DCB'))[0] \
            .content.decode()
        self.assertIn('5C8F2016-ED3C-4E31-8633-CD8984FD7DCB|84', body)
        self.assertIn('เพิ่งเพิ่ม', body)

    def test_post_sends_only_changed_cells(self):
        cells = [f'{g}|{m}' for g in (ADMIN, UTIL) for m in (84, 85, 97, 88)]
        orig = [f'{g}|{m}' for g, m in MATRIX['grants']]
        granted = [c for c in cells if c not in (f'{UTIL}|85',)] + []   # ถอน UTIL อัปโหลด, ให้ UTIL ที่เหลือ
        req = make_request('post', '/admin/permissions/', {'cells': cells, 'grant': granted, 'orig': orig})
        resp, saver = self.call(req)
        self.assertEqual(resp.status_code, 302)
        changes = saver.call_args.args[0]
        self.assertIn({'group_id': UTIL, 'menu_id': 85, 'grant': False}, changes)
        self.assertIn({'group_id': UTIL, 'menu_id': 84, 'grant': True}, changes)
        self.assertNotIn(ADMIN, {c['group_id'] for c in changes})
        self.assertEqual(req.activity_result['permission_changes'][0]['group_name'], 'ค่าสาธารณูปโภค')

    def test_change_by_other_admin_meanwhile_is_not_overwritten(self):
        # หน้าเปิดตอน UTIL ยังไม่มี 84 -- ระหว่างนั้นอีกคนให้ 84 ไปแล้ว (อยู่ใน DB) ผู้ใช้นี้แก้แค่ 97
        cells = [f'{UTIL}|{m}' for m in (84, 85, 97, 88)]
        orig = [f'{UTIL}|85', f'{UTIL}|88']
        req = make_request('post', '/admin/permissions/', {
            'cells': cells, 'grant': orig + [f'{UTIL}|97'], 'orig': orig})
        with mock.patch.object(service, 'fetch_permission_matrix', return_value={
                **MATRIX, 'grants': MATRIX['grants'] | {(UTIL, 84)}}), \
                mock.patch.object(service, 'fetch_active_groups', return_value=ACTIVE), \
                mock.patch.object(service, 'save_permission_changes', side_effect=lambda c, u: c) as saver:
            view_module.group_permissions(req)
        self.assertEqual(saver.call_args.args[0], [{'group_id': UTIL, 'menu_id': 97, 'grant': True}])

    def test_page_shows_refresh_from_settings_and_orig_state(self):
        with override_settings(CMS_ACCESS_REFRESH_SECONDS=300):
            body = self.call(make_request('get', '/admin/permissions/'))[0].content.decode()
        self.assertIn('ภายใน 5 นาที', body)
        self.assertIn(f'name="orig" value="{UTIL}|88"', body)
        self.assertNotIn(f'name="orig" value="{UTIL}|84"', body)

    def test_service_error_shows_message(self):
        req = make_request('post', '/admin/permissions/', {'cells': [f'{UTIL}|84'], 'grant': [f'{UTIL}|84']})
        resp, _ = self.call(req, save={'side_effect': RuntimeError('db')})
        self.assertEqual(resp.status_code, 200)
        self.assertIn('ยังไม่มีอะไรถูกเปลี่ยน', resp.content.decode())

    def test_only_admins_can_open(self):
        mw = permission_middleware.CMSMenuPermissionMiddleware(lambda r: HttpResponse())
        req = make_request('get', '/admin/permissions/')
        req.session['cms_permissions'] = {'invoice_print': True}
        req.session['cms_groups'] = [{'id': UTIL, 'name': 'x'}]
        import time
        from meters.permissions import ACCESS_CHECKED_AT_KEY
        req.session[ACCESS_CHECKED_AT_KEY] = int(time.time())
        from django.urls import resolve
        req.resolver_match = resolve('/admin/permissions/')
        self.assertEqual(mw.process_view(req, None, (), {}).status_code, 404)
        req.session['cms_groups'] = [{'id': ADMIN, 'name': 'Admin'}]
        self.assertIsNone(mw.process_view(req, None, (), {}))


class LogTests(NoDbTestCase):
    def test_log_lists_each_change(self):
        req = make_request('post', '/admin/permissions/')
        req.activity_result = {'permission_changes': [
            {'group_id': UTIL, 'menu_id': 85, 'grant': False, 'group_name': 'ค่าสาธารณูปโภค', 'menu_label': 'อัปโหลดไฟล์'},
            {'group_id': UTIL, 'menu_id': 84, 'grant': True, 'group_name': 'ค่าสาธารณูปโภค', 'menu_label': 'จัดการมิเตอร์'}]}
        data = log_middleware._permission_build(req, {}, None, HttpResponseRedirect('/'))
        self.assertEqual(data['action'], activity_log.ACTION_PERMISSION_SAVE)
        self.assertIn('ถอนสิทธิ์ ค่าสาธารณูปโภค → อัปโหลดไฟล์', data['detail'])
        self.assertIn('\n', data['detail'])
        self.assertNotIn(activity_log.ACTION_PERMISSION_SAVE, activity_log.allowed_actions_for({'excel_upload': True}))

    def test_nothing_changed_not_logged(self):
        req = make_request('post', '/admin/permissions/')
        req.activity_result = {'permission_changes': []}
        self.assertIsNone(log_middleware._permission_build(req, {}, None, HttpResponseRedirect('/')))
