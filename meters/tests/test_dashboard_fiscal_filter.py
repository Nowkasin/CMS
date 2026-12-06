from datetime import date
from unittest.mock import MagicMock, patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase

from meters.views.space_dashboard import space_dashboard


class DashboardFiscalFilterTests(SimpleTestCase):
    def run_dashboard(self, params=None, *, active=date(2026, 11, 30), closed=None, render_html=False):
        request = RequestFactory().get('/', params or {})
        request.user = MagicMock(username='tester')
        request.session = {'cms_permissions': {'dashboard_group': True, 'space_dashboard_view': True}}
        with patch('meters.views.space_dashboard.get_period_navigation', return_value=(active, closed or [])), \
             patch('meters.views.space_dashboard.timezone.localdate', return_value=date(2026, 12, 2)), \
             patch('meters.views.space_dashboard.load_space_period', return_value={'rows': [], 'closed': True}) as load, \
             patch('meters.views.space_dashboard.dashboard_reference_data', return_value=({}, {}, {})):
            if render_html:
                return space_dashboard(request), load
            with patch('meters.views.space_dashboard.render', return_value=HttpResponse()) as render:
                space_dashboard(request)
            return render.call_args.args[2], load

    def test_year_selects_latest_month_across_calendar_year_boundary(self):
        latest = date(2026, 9, 30)
        context, load = self.run_dashboard({'fiscal_year': '2569'}, closed=[date(2025, 10, 31), latest])
        load.assert_called_once_with(latest, report=True)
        self.assertEqual(context['fiscal_year_be'], 2569)
        self.assertEqual(context['fiscal_range'], 'ต.ค. 2568 – ก.ย. 2569')
        self.assertEqual(context['fiscal_years'], [2570, 2569])

    def test_default_chooses_latest_month_not_reopened_older_month(self):
        latest = date(2026, 11, 30)
        context, load = self.run_dashboard(active=date(2026, 10, 31), closed=[latest])
        load.assert_called_once_with(latest, report=True)
        self.assertEqual(context['period_label'], 'พฤศจิกายน 2569')

    def test_future_period_does_not_replace_latest_available_month(self):
        latest = date(2026, 11, 30)
        _, load = self.run_dashboard({'fiscal_year': '2570'}, active=date(2027, 1, 31), closed=[latest])
        load.assert_called_once_with(latest, report=True)

    def test_invalid_year_does_not_read_period(self):
        for value in ('bad', '', '2560', '2571'):
            context, load = self.run_dashboard({'fiscal_year': value})
            self.assertIn('error', context)
            load.assert_not_called()

    def test_empty_database_shows_no_years_or_summary(self):
        context, load = self.run_dashboard(active=None)
        self.assertEqual(context['fiscal_years'], [])
        load.assert_not_called()

    def test_reopened_november_uses_closed_october_and_hides_november_figures(self):
        october = date(2026, 10, 31)
        context, load = self.run_dashboard({'fiscal_year': '2570'}, closed=[october])
        load.assert_called_once_with(october, report=True)
        self.assertEqual(context['period_label'], 'ตุลาคม 2569')
        self.assertIsNone(context['trend'][1]['summary'])
        self.assertIn('ยังไม่ปิดรอบ', context['trend'][1]['empty_label'])
        self.assertTrue(context['trend'][0]['selected'])

    def test_year_with_only_open_round_does_not_read_snapshot_or_show_summary(self):
        context, load = self.run_dashboard({'fiscal_year': '2570'})
        load.assert_not_called()
        self.assertNotIn('summary', context)
        self.assertEqual(context['fiscal_year_be'], 2570)

    def test_explicit_legacy_open_period_is_rejected_without_reading_rows(self):
        context, load = self.run_dashboard({'period': '2026-11-30'}, closed=[date(2026, 10, 31)])
        load.assert_not_called()
        self.assertIn('error', context)

    def test_after_november_is_closed_it_becomes_latest_report(self):
        november = date(2026, 11, 30)
        context, load = self.run_dashboard({'fiscal_year': '2570'}, active=date(2026, 12, 31), closed=[date(2026, 10, 31), november])
        load.assert_called_once_with(november, report=True)
        self.assertEqual(context['period_label'], 'พฤศจิกายน 2569')

    def test_render_open_only_year_shows_explanation_without_numbers(self):
        response, load = self.run_dashboard({'fiscal_year': '2570'}, render_html=True)
        load.assert_not_called()
        self.assertContains(response, 'ยังไม่มีรอบที่ปิดแล้ว')
        self.assertNotContains(response, 'Occupancy Rate')

    def test_render_has_fiscal_filter_and_explains_monthly_totals(self):
        response, _ = self.run_dashboard(closed=[date(2026, 11, 30)], render_html=True)
        self.assertContains(response, 'name="fiscal_year"')
        self.assertNotContains(response, 'name="month"')
        self.assertNotContains(response, 'name="year"')
        self.assertContains(response, 'ปีงบประมาณ 2570 (ต.ค. 2569 – ก.ย. 2570)')
        self.assertContains(response, 'ยอดรวมและตารางแสดงข้อมูลเดือน พฤศจิกายน 2569')
        self.assertContains(response, 'ไม่ใช่ยอดสะสมทั้งปีงบประมาณ')
