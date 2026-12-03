from datetime import date
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase

from meters.services.space_comparison import compare_closed_space_periods, compare_space_rows
from meters.views.space_comparison import space_period_comparison

CANCELLED = {'Shop_Sell_BI': 'ยกเลิก', 'Business_Types_BI': 'ยกเลิก', 'Shop_name_BI': 'ยกเลิก',
             'Objective_Desc_BI': 'ยกเลิก', 'Floor_BI': 'ยกเลิก'}


def area(code, **values):
    return {'SubArea_id': code, 'SubArea_name': f'พื้นที่ {code}', 'Shop_name_BI': 'ร้านเดิม', **values}


class CompareCancelledRowsTests(SimpleTestCase):
    def test_area_cancelled_this_round_is_not_reported_as_missing(self):
        previous = [area('A1'), area('A2'), area('A3')]
        current = [area('A1')]
        result = compare_space_rows(current, previous, [area('A2', **CANCELLED)])
        self.assertEqual(result['counts'], {'added': 0, 'changed': 0, 'removed': 1, 'cancelled': 1, 'unchanged': 1})
        kinds = {item['code']: item['kind'] for item in result['changes']}
        self.assertEqual(kinds, {'A2': 'cancelled', 'A3': 'removed'})
        cancelled = next(item for item in result['changes'] if item['code'] == 'A2')
        shop = next(field for field in cancelled['fields'] if field['label'] == 'ชื่อร้านค้า')
        self.assertEqual((shop['old'], shop['new']), ('ร้านเดิม', 'ยกเลิก'))

    def test_without_cancelled_rows_behaves_as_before(self):
        result = compare_space_rows([], [area('A1')])
        self.assertEqual(result['counts']['removed'], 1)
        self.assertEqual(result['counts']['cancelled'], 0)

    def test_already_cancelled_before_is_not_counted_again(self):
        # รอบก่อนก็ยกเลิกแล้ว (ไม่อยู่ในรายงานทั้งสองรอบ) จึงไม่ใช่การเปลี่ยนแปลง
        result = compare_space_rows([], [], [area('A9', **CANCELLED)])
        self.assertEqual(result['changes'], [])
        self.assertEqual(sum(result['counts'].values()), 0)

    def test_closed_periods_pass_cancelled_rows_of_latest(self):
        latest, previous = date(2026, 11, 30), date(2026, 10, 31)
        periods = {
            latest: {'rows': [], 'closed': True, 'cancelled_rows': [area('A1', **CANCELLED)]},
            previous: {'rows': [area('A1')], 'closed': True, 'cancelled_rows': []},
        }
        with patch('meters.services.space_comparison.load_space_period', side_effect=lambda day, report: periods[day]):
            result = compare_closed_space_periods(latest, previous)
        self.assertEqual(result['counts']['cancelled'], 1)


class ComparisonCancelledViewTests(SimpleTestCase):
    def render(self, params):
        request = RequestFactory().get('/', params)
        request.session = {'cms_permissions': {'space_profile_view': True}}
        request.user = MagicMock(username='tester')
        result = compare_space_rows([area('A1')], [area('A1'), area('A2'), area('A3')], [area('A2', **CANCELLED)])
        with patch('meters.views.space_comparison.get_period_navigation',
                   return_value=(date(2026, 12, 31), [date(2026, 11, 30), date(2026, 10, 31)])), \
                patch('meters.views.space_comparison.compare_closed_space_periods', return_value=result):
            return space_period_comparison(request)

    def test_card_and_badge_show_cancelled(self):
        body = self.render({}).content.decode()
        self.assertIn('ยกเลิกในรอบล่าสุด', body)
        self.assertIn('kind=cancelled', body)
        self.assertIn('bg-red-50 text-red-700">ยกเลิกในรอบล่าสุด</span>', body)

    def test_filter_by_cancelled_kind(self):
        body = self.render({'kind': 'cancelled'}).content.decode()
        self.assertIn('>A2<', body)
        self.assertNotIn('>A3<', body)
