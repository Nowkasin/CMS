from datetime import date
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase

from meters.services.space_profile import visible_space_rows
from meters.views.space_profile import space_profile_preview


FIELDS = ('Shop_Sell_BI', 'Business_Types_BI', 'Shop_name_BI', 'Objective_Desc_BI')


class CancelledSpaceVisibilityTests(SimpleTestCase):
    def test_hides_only_four_exact_cancelled_values_ignoring_outer_spaces(self):
        cancelled = {'SubArea_id': 'HIDDEN', **dict.fromkeys(FIELDS, ' ยกเลิก ')}
        partial = {**cancelled, 'SubArea_id': 'PARTIAL', 'Shop_name_BI': None}
        other = {**cancelled, 'SubArea_id': 'OTHER', 'Shop_name_BI': 'ยกเลิกแล้ว'}
        rows = [cancelled, partial, other, {'SubArea_id': 'EMPTY'}]
        self.assertEqual(visible_space_rows(rows), rows[1:])
        self.assertEqual(len(rows), 4)
        self.assertEqual(visible_space_rows([]), [])

    def test_only_work_tab_shows_cancelled_rows_in_options_counts_and_list(self):
        day = date(2026, 5, 31)
        cancelled = {'SubArea_id': 'HIDDEN', **dict.fromkeys(FIELDS, 'ยกเลิก')}
        visible = {'SubArea_id': 'VISIBLE', 'Business_Types_BI': 'อาหาร'}
        for tab in ('work', 'history'):
            request = RequestFactory().get('/', {'tab': tab, 'period': day.isoformat()})
            request.user = MagicMock(username='editor')
            request.session = {'cms_permissions': {'space_profile_view': True}}
            with patch('meters.views.space_profile.get_period_navigation', return_value=(day, [day])), patch('meters.views.space_profile.load_space_period', return_value={'rows': [cancelled, visible] if tab == 'work' else [visible], 'closed': tab == 'history', 'editable': tab == 'work'}) as load:
                response = space_profile_preview(request)
            load.assert_called_once_with(day, report=tab == 'history')
            self.assertContains(response, 'VISIBLE')
            if tab == 'work':
                self.assertContains(response, 'HIDDEN')
                self.assertContains(response, 'พบ 2 จาก 2 รายการ')
                self.assertContains(response, 'value="value:ยกเลิก"')
                self.assertContains(response, 'ทั้งหมด 2 พื้นที่')
            else:
                self.assertNotContains(response, 'HIDDEN')
                self.assertContains(response, 'พบ 1 จาก 1 รายการ')
                self.assertNotContains(response, 'value="value:ยกเลิก"')

    def test_all_cancelled_still_shows_list_and_keeps_close_scope(self):
        day = date(2026, 5, 31)
        request = RequestFactory().get('/')
        request.user = MagicMock(username='editor')
        request.session = {'cms_permissions': {'space_profile_view': True}}
        with patch('meters.views.space_profile.get_period_navigation', return_value=(day, [])), patch('meters.views.space_profile.load_space_period', return_value={'rows': [{'SubArea_id': 'HIDDEN', **dict.fromkeys(FIELDS, 'ยกเลิก')}], 'closed': False, 'editable': True}):
            response = space_profile_preview(request)
        self.assertContains(response, 'พบ 1 จาก 1 รายการ')
        self.assertContains(response, 'HIDDEN')
        self.assertContains(response, 'ทั้งหมด 1 พื้นที่')
