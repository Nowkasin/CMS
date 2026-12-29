import datetime
import importlib
from decimal import Decimal
from unittest import mock

from django.test import override_settings

from meters.permission_middleware import CMSMenuPermissionMiddleware
from meters.services import reading_unlock as service

from .helpers import NoDbTestCase, fake_connection
from .test_ct import make_request

view_module = importlib.import_module('meters.views.reading_unlock')
ADMIN_ID = '9B148353-6383-40D7-B3B8-F04FC8C5A4C5'


def row(reading_id, paid=0, type_cd=8):
    return (reading_id, 9, 'C1/2569', 'D1', datetime.date(2026, 12, 1), 2569, 11, 100, 125, Decimal('150'),
            f'M{reading_id}', type_cd, 'S1', paid)


def connection(rows, pending=(), fail_on=None):
    def handler(sql, params):
        if fail_on and fail_on in sql:
            raise RuntimeError('raw db error')
        if 'target.Reading_id = ?' in sql:
            return list(rows)
        if 'Contract_F22_tr' in sql:
            return list(pending)
        return None
    return fake_connection(handler)


class UnlockServiceTests(NoDbTestCase):
    def run_unlock(self, conn, doc='D1'):
        with mock.patch.object(service, 'get_db_connection', return_value=conn):
            return service.unlock_billed_document(1, doc, 'จดผิด', 'admin')

    def test_clears_whole_document_with_log_in_same_transaction(self):
        conn, cursor = connection([row(1), row(2, type_cd=9)])
        document = self.run_unlock(conn)
        self.assertEqual((len(document['readings']), document['total']), (2, Decimal('300')))
        update = [(sql, params) for sql, params in cursor.executed if 'UPDATE dbo' in sql]
        self.assertEqual(len(update), 1)
        self.assertIn('Contract_fi_date = NULL', update[0][0])
        self.assertEqual(update[0][1], ('admin', 9, 'D1'))
        log = next(params for sql, params in cursor.executed if 'Activity_Log_Add' in sql)
        self.assertEqual(log[0], 'reading_unlock')
        for text in ('D1', 'จดผิด', 'M1', 'M2'):
            self.assertIn(text, log[-1])
        conn.commit.assert_called_once()

    def test_refuses_changed_missing_or_paid_document(self):
        for rows, doc in (([row(1)], 'OLD'), ([], 'D1'), ([row(1), row(2, paid=1)], 'D1')):
            with self.subTest(rows=len(rows), doc=doc):
                conn, cursor = connection(rows)
                with self.assertRaises(service.ReadingUnlockError):
                    self.run_unlock(conn, doc)
                self.assertFalse(any('UPDATE dbo' in sql for sql, _ in cursor.executed))
                conn.commit.assert_not_called()

    def test_log_failure_rolls_back(self):
        conn, _ = connection([row(1)], fail_on='Activity_Log_Add')
        with self.assertRaises(RuntimeError):
            self.run_unlock(conn)
        conn.commit.assert_not_called()
        conn.rollback.assert_called_once()


class UnlockPageTests(NoDbTestCase):
    def call(self, method='get', data=None, rows=(row(1), row(2)), pending=(), fail_on=None):
        conn, cursor = connection(rows, pending, fail_on)
        with mock.patch.object(service, 'get_db_connection', return_value=conn):
            response = view_module.reading_unlock(make_request(method, '/dashboard/unlock/1/', data), 1)
        return response, conn, cursor

    def test_page_lists_all_meters_and_warns_about_pending_batch(self):
        body = self.call(pending=[('somchai',)])[0].content.decode()
        for text in ('M1', 'M2', '2 มิเตอร์', 'ชุด F22 เดิมยังค้าง', 'somchai'):
            self.assertIn(text, body)
        self.assertNotIn('ชุด F22 เดิมยังค้าง', self.call()[0].content.decode())

    def test_paid_document_has_no_form_and_unbilled_is_404(self):
        self.assertNotIn('name="sap_cancelled"', self.call(rows=[row(1, paid=1)])[0].content.decode())
        self.assertEqual(self.call(rows=[])[0].status_code, 404)

    def test_post_needs_confirmation_and_reason(self):
        for data in ({'doc': 'D1', 'reason': 'x'}, {'doc': 'D1', 'sap_cancelled': '1', 'reason': ' '},
                     {'doc': 'D1', 'sap_cancelled': '1', 'reason': 'x' * 301}):
            response, conn, _ = self.call('post', data)
            self.assertEqual(response.status_code, 200)
            conn.commit.assert_not_called()

    def test_post_unlocks_and_returns_to_same_period(self):
        data = {'doc': 'D1', 'sap_cancelled': '1', 'reason': 'จดผิด'}
        response, conn, _ = self.call('post', data)
        conn.commit.assert_called_once()
        self.assertEqual(response.url, '/dashboard/edit/S1/?year=2569&month=11&contract=9&unlocked=1')
        body = self.call('post', data, fail_on='UPDATE dbo')[0].content.decode()
        self.assertIn('ปลดล็อกไม่สำเร็จ', body)
        self.assertNotIn('raw db error', body)

    @override_settings(CMS_ADMIN_GROUP_IDS=[ADMIN_ID])
    def test_only_admin_group_can_open(self):
        middleware = CMSMenuPermissionMiddleware(lambda request: None)
        for group, allowed in ((ADMIN_ID, True), ('X', False)):
            request = make_request('get', '/dashboard/unlock/1/')
            request.user = mock.Mock(is_authenticated=True)
            request.session.update({'cms_groups': [{'id': group}], 'cms_permissions': {'dashboard_view': True}})
            request.resolver_match = mock.Mock(url_name='reading_unlock')
            response = middleware.process_view(request, None, (), {})
            self.assertEqual(response is None, allowed)
