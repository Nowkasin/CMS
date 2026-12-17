from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase

from meters.services.space_dashboard import occupancy_performance, fiscal_year_start, fiscal_months
from meters.views.space_dashboard import space_dashboard


class OccupancyRulesTests(SimpleTestCase):
    def test_month_and_buddhist_year_select_existing_period(self):
        target = date(2026, 10, 31)
        request = RequestFactory().get('/', {'month': '10', 'year': '2569'})
        request.session = {'cms_permissions': {'dashboard_group': True, 'space_dashboard_view': True}}
        with patch('meters.views.space_dashboard.get_period_navigation', return_value=(date(2027, 1, 31), [target])), patch('meters.views.space_dashboard.load_space_period', return_value={'rows': [], 'closed': True}) as load, patch('meters.views.space_dashboard.dashboard_reference_data', return_value=({}, {}, {})), patch('meters.views.space_dashboard.render', return_value=HttpResponse()) as render:
            space_dashboard(request)
        load.assert_called_once_with(target, report=True)
        context = render.call_args.args[2]
        self.assertEqual(context['selected_month'], 10)
        self.assertEqual(context['selected_calendar_year'], 2569)
        self.assertEqual(context['calendar_years'], [2570, 2569])

    def test_invalid_or_unavailable_month_year_never_loads_period(self):
        for values in ({'month': 'bad', 'year': '2569'}, {'month': '13', 'year': '2569'}, {'year': '2569'}, {'month': '1', 'year': '2569'}):
            request = RequestFactory().get('/', values)
            request.session = {'cms_permissions': {'dashboard_group': True, 'space_dashboard_view': True}}
            with patch('meters.views.space_dashboard.get_period_navigation', return_value=(date(2026, 10, 31), [])), patch('meters.views.space_dashboard.load_space_period') as load, patch('meters.views.space_dashboard.render', return_value=HttpResponse()) as render:
                space_dashboard(request)
            load.assert_not_called()
            self.assertIn('error', render.call_args.args[2])

    def test_thresholds_and_gap_in_percentage_points(self):
        for occupied, total, status, gap in [
            (0, 100, 'urgent', '-95.00'), (79, 100, 'urgent', '-16.00'),
            (80, 100, 'watch', '-15.00'), (89, 100, 'watch', '-6.00'),
            (90, 100, 'watch', '-5.00'), (94, 100, 'watch', '-1.00'),
            (95, 100, 'target', '0.00'), (96, 100, 'above', '1.00'),
            (100, 100, 'above', '5.00'), (342, 365, 'watch', '-1.30'),
        ]:
            with self.subTest(occupied=occupied, total=total):
                result = occupancy_performance({'occupied': occupied, 'total': total})
                self.assertEqual(result['status'], status)
                self.assertEqual(result['gap'], Decimal(gap))
                self.assertEqual(result['target'], 95)
        self.assertEqual(occupancy_performance({'occupied': 949999, 'total': 1000000})['status'], 'watch')
        self.assertEqual(occupancy_performance({'occupied': 950001, 'total': 1000000})['status'], 'above')
        self.assertIsNone(occupancy_performance({'occupied': 0, 'total': 0})['gap'])

    def test_fiscal_year_rolls_in_october_including_january(self):
        for day, start in [
            (date(2026, 9, 30), 2025), (date(2026, 10, 31), 2026),
            (date(2027, 1, 31), 2026), (date(2027, 9, 30), 2026),
            (date(2027, 10, 31), 2027),
        ]:
            with self.subTest(day=day):
                self.assertEqual(fiscal_year_start(day), start)
                months = fiscal_months(day)
                self.assertEqual(months[0], (start, 10))
                self.assertEqual(months[-1], (start + 1, 9))
                self.assertEqual(len(set(months)), 12)

    def test_view_loads_fiscal_range_and_keeps_unavailable_months_empty(self):
        today = patch('meters.views.space_dashboard.timezone.localdate', return_value=date(2027, 1, 15))
        today.start()
        self.addCleanup(today.stop)
        day = date(2027, 1, 31)
        request = RequestFactory().get('/')
        request.session = {'cms_permissions': {'dashboard_group': True, 'space_dashboard_view': True}}
        rows = [{'SubArea_id': 'A', 'Status_Area': 'เช่าอยู่'}]
        with patch('meters.views.space_dashboard.get_period_navigation', return_value=(None, [day, date(2026, 10, 31)])), patch('meters.views.space_dashboard.load_space_period', return_value={'rows': rows, 'closed': True}), patch('meters.views.space_dashboard.dashboard_reference_data', return_value=({}, {}, {(2026, 10): rows})) as reference, patch('meters.views.space_dashboard.render', return_value=HttpResponse()) as render:
            space_dashboard(request)
        reference.assert_called_once_with(2026)
        context = render.call_args.args[2]
        self.assertEqual(context['fiscal_year_be'], 2570)
        self.assertEqual(context['fiscal_range'], 'ต.ค. 2569 – ก.ย. 2570')
        self.assertTrue(context['trend'][3]['selected'])
        self.assertEqual(context['trend'][3]['performance']['status'], 'above')
        self.assertIsNone(context['trend'][1]['summary'])
        self.assertIn('2569', context['trend'][0]['label'])
        self.assertIn('2570', context['trend'][-1]['label'])


class ChartBarGeometryTests(SimpleTestCase):
    """ป้ายตัวเลขอยู่เหนือแท่งเสมอ และแท่ง 95% แตะเส้นประเป้าหมายพอดี"""

    def test_label_always_above_bar(self):
        from meters.views.space_dashboard import chart_bar_geometry

        for rate in (0, 50, 80, 86.14, 95, 100):
            geometry = chart_bar_geometry(rate)
            self.assertAlmostEqual(geometry['label_y'], geometry['bar_y'] - 7)

    def test_target_rate_meets_target_line(self):
        from meters.views.space_dashboard import CHART_TARGET_Y, chart_bar_geometry

        self.assertAlmostEqual(chart_bar_geometry(95)['bar_y'], CHART_TARGET_Y)

    def test_label_has_background_halo_over_target_line(self):
        # ป้ายราว 84-92% ตรงกับเส้นประ -- ต้องมีขอบสีพื้นหลังบังเส้นใต้ตัวเลข
        from pathlib import Path

        from django.conf import settings

        html = (Path(settings.BASE_DIR) / 'templates/meters/space_dashboard.html').read_text(encoding='utf-8')
        self.assertIn('paint-order="stroke" class="stroke-slate-50', html)

    def test_empty_month_has_zero_height(self):
        from meters.views.space_dashboard import chart_bar_geometry

        self.assertEqual(chart_bar_geometry(None)['bar_height'], 0)
