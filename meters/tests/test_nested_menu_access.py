from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from meters.services import access


class NestedMenuAccessTests(SimpleTestCase):
    def test_login_keeps_child_and_grandchild_permissions_without_inheritance(self):
        conn = MagicMock()
        cursor = conn.cursor.return_value
        cursor.fetchall.side_effect = [
            [('P1', '', 'Test', 'User', '5029')],
            [('G1', 'Staff')],
            [
                (83, 'water_electric_new', 'CMS', '/', 9, 0, 83),
                (96, 'space_dashboard_view', 'Spaces', '/dashboard/spaces/', 11, 88, 83),
            ],
        ]
        with patch.object(access, 'get_db_connection', return_value=conn):
            result = access.fetch_user_access('test')
        self.assertTrue(result['has_cms_access'])
        self.assertEqual(result['permissions'], {'space_dashboard_view': True})
        self.assertEqual(result['menu_ids'], [96])
        self.assertNotIn('dashboard_view', result['permissions'])
        conn.close.assert_called_once()
        conn.commit.assert_not_called()

    def test_simulated_group_uses_the_same_menu_tree(self):
        conn = MagicMock()
        cursor = conn.cursor.return_value
        cursor.fetchall.return_value = [('G1', 'Staff', 'space_dashboard_view')]
        with patch.object(access, 'get_db_connection', return_value=conn):
            result = access.fetch_group_access('G1')
        self.assertEqual(result['permissions'], {'space_dashboard_view': True})
        sql = cursor.execute.call_args.args[0]
        self.assertIn('INNER JOIN cms_tree', sql)
        self.assertIn('tree.depth > 0', sql)
        self.assertEqual(cursor.execute.call_args.args[1:], (access.CMS_PARENT_MENU_KEY, 'G1'))

    def test_empty_or_failed_group_lookup_closes_connection(self):
        conn = MagicMock()
        cursor = conn.cursor.return_value
        cursor.fetchall.return_value = []
        with patch.object(access, 'get_db_connection', return_value=conn):
            self.assertIsNone(access.fetch_group_access('G1'))
        conn.close.assert_called_once()
        cursor.execute.side_effect = RuntimeError('database unavailable')
        conn.reset_mock()
        with patch.object(access, 'get_db_connection', return_value=conn):
            with self.assertRaises(RuntimeError):
                access.fetch_group_access('G1')
        conn.close.assert_called_once()
