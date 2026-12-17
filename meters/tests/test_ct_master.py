"""Master อัตรา CT -- SQL Server mock ทั้งหมด"""
import importlib
from unittest import mock

from meters.services import ct_master as service

from .helpers import NoDbTestCase, fake_connection
from .test_ct import make_request

view = importlib.import_module('meters.views.ct_master')


class ServiceTests(NoDbTestCase):
    def _save(self, fn, *args, existing=None):
        conn, cursor = fake_connection(lambda sql, params: existing if 'UPDLOCK' in sql or 'SELECT Ct_primary' in sql else None)
        with mock.patch.object(service, 'get_db_connection', return_value=conn):
            result = fn(*args)
        return result, cursor, conn

    def test_add_new_ratio_inserts(self):
        _, cursor, conn = self._save(service.add_ct_ratio, 1000, 'u')
        self.assertIn('INSERT INTO dbo.Contract_meter_ct_ms', cursor.executed[-1][0])
        conn.commit.assert_called_once()

    def test_add_existing_inactive_reopens(self):
        _, cursor, _ = self._save(service.add_ct_ratio, 1000, 'u', existing=(7, False))
        self.assertIn('SET UseOrNot = 1', cursor.executed[-1][0])

    def test_add_rejects_duplicate_and_bad_values(self):
        with self.assertRaises(ValueError):
            self._save(service.add_ct_ratio, 1000, 'u', existing=(7, True))
        for bad in (5, 0, None, 10 ** 9):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                service.add_ct_ratio(bad, 'u')

    def test_options_keep_meter_current_ratio(self):
        with mock.patch.object(service, 'fetch_ct_ratios', return_value=[{'Ct_primary': 500}, {'Ct_primary': 800}]):
            self.assertEqual(service.ct_primary_options(250), [250, 500, 800])
            self.assertEqual(service.ct_primary_options(800), [500, 800])


class PageTests(NoDbTestCase):
    def test_list_and_toggle(self):
        rows = [{'Ct_id': 1, 'Ct_primary': 800, 'UseOrNot': True, 'meters_using': 2}]
        with mock.patch.object(service, 'fetch_ct_ratios', return_value=rows):
            body = view.ct_master(make_request('get', '/ct-ratios/')).content.decode()
        self.assertIn('800/5', body)
        self.assertIn('×160', body)
        req = make_request('post', '/ct-ratios/', {'action': 'toggle', 'ct_id': '1', 'active': '0'})
        with mock.patch.object(service, 'set_ct_active', return_value=800) as toggle:
            resp = view.ct_master(req)
        self.assertEqual(resp.status_code, 302)
        toggle.assert_called_once_with(1, False, 'bob')
        self.assertEqual(req.activity_result, {'ct': 'ปิดใช้งาน 800/5'})

    def test_count_ignores_disabled_meters(self):

        conn, cursor = fake_connection(lambda sql, params: [])
        cursor.description = [('Ct_id',), ('Ct_primary',), ('UseOrNot',), ('meters_using',)]
        with mock.patch.object(service, 'get_db_connection', return_value=conn):
            service.fetch_ct_ratios()
        self.assertIn('m.UseOrNot = 1', cursor.executed[0][0])

    def test_toggle_with_bad_id_does_nothing(self):
        with mock.patch.object(service, 'set_ct_active') as toggle, \
                mock.patch.object(service, 'fetch_ct_ratios', return_value=[]):
            resp = view.ct_master(make_request('post', '/ct-ratios/', {
                'action': 'toggle', 'ct_id': 'abc', 'active': '0'}))
        toggle.assert_not_called()
        self.assertEqual(resp.status_code, 302)

    def test_add_error_keeps_typed_value(self):
        req = make_request('post', '/ct-ratios/', {'ct_primary': '3'})
        with mock.patch.object(service, 'fetch_ct_ratios', return_value=[]):
            body = view.ct_master(req).content.decode()
        self.assertIn('มากกว่า 5', body)
        self.assertIn('value="3"', body)
