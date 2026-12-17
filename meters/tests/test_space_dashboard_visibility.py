from datetime import date
from unittest.mock import MagicMock, patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase

from meters.services.space_dashboard import summarize_spaces, grouped_spaces, dashboard_reference_data
from meters.views.space_dashboard import space_dashboard


class SpaceDashboardVisibilityTests(SimpleTestCase):
    def rows(self):
        return [
            {'SubArea_id': 'A1', 'Status_Area': 'เช่าอยู่', 'Business_Types_BI': None},
            {'SubArea_id': 'A2', 'Status_Area': 'ว่าง', 'Shop_Sell_BI': 'ยกเลิก',
             'Business_Types_BI': 'ยกเลิก', 'Shop_name_BI': 'ยกเลิก', 'Objective_Desc_BI': ' ยกเลิก '},
            {'SubArea_id': 'A3', 'Status_Area': 'ว่าง', 'Business_Types_BI': 'ยกเลิก'},
        ]

    def test_cards_and_groups_exclude_all_four_cancelled_but_keep_incomplete_rows(self):
        rows = self.rows()
        summary = summarize_spaces(rows)
        self.assertEqual(summary['total'], 2)
        self.assertEqual(summary['rate'], 50)
        self.assertEqual(summary['occupied'], 1)
        self.assertEqual(summary['vacant'], 1)
        groups = grouped_spaces(rows, ('Business_Types_BI',))
        self.assertEqual(sum(row['total'] for row in groups), 2)
        self.assertEqual(next(row['total'] for row in groups if row['label'] == 'ไม่ระบุ'), 1)
        self.assertEqual(len(rows), 3)
        self.assertIsNone(summarize_spaces([rows[1]])['rate'])
        self.assertEqual(grouped_spaces([rows[1]], ('Business_Types_BI',)), [])

    def test_monthly_query_keeps_details_from_each_snapshot(self):
        conn = MagicMock()
        cursor = conn.cursor.return_value
        cursor.fetchall.side_effect = [
            [], [],
            [
                (date(2026, 10, 31), 'A2', 'ว่าง', None, None, None, None),
                (date(2026, 11, 30), 'A2', 'ว่าง', 'ยกเลิก', 'ยกเลิก', 'ยกเลิก', 'ยกเลิก'),
            ],
        ]
        with patch('meters.services.space_dashboard.get_db_connection', return_value=conn):
            _, _, months = dashboard_reference_data(2026)
        self.assertEqual(summarize_spaces(months[(2026, 10)])['total'], 1)
        self.assertEqual(summarize_spaces(months[(2026, 11)])['total'], 0)
        self.assertEqual(cursor.execute.call_args.args[1:], (date(2026, 10, 1), date(2027, 10, 1)))
        conn.commit.assert_not_called()
        conn.close.assert_called_once()

    def test_open_and_closed_dashboard_use_same_rule_for_cards_tables_and_trend(self):
        day = date(2026, 10, 31)
        rows = self.rows()
        request = RequestFactory().get('/', {'period': day.isoformat()})
        request.session = {'cms_permissions': {'dashboard_group': True, 'space_dashboard_view': True}}
        for closed in (False, True):
            with patch('meters.views.space_dashboard.get_period_navigation', return_value=(day, [day])), patch('meters.views.space_dashboard.load_space_period', return_value={'rows': rows, 'closed': closed}), patch('meters.views.space_dashboard.dashboard_reference_data', return_value=({}, {}, {(2026, 10): rows})), patch('meters.views.space_dashboard.render', return_value=HttpResponse()) as render:
                space_dashboard(request)
            context = render.call_args.args[2]
            if not closed:
                self.assertIn('error', context)
                self.assertNotIn('summary', context)
                continue
            self.assertEqual(context['summary']['total'], 2)
            self.assertEqual(context['trend'][0]['summary']['total'], 2)
            for group in context['groups']:
                self.assertEqual(sum(item['total'] for item in group['rows']), 2)
