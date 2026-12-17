from datetime import date
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase

from meters.services.space_comparison import compare_closed_space_periods, compare_space_rows
from meters.services.space_profile import SpaceProfileError
from meters.views.space_profile import space_profile_preview
from meters.views.space_comparison import space_period_comparison
from django.urls import reverse, resolve
from meters.permissions import URL_PERMISSION_MAP


class SpaceComparisonTests(SimpleTestCase):
    latest, previous = date(2026, 11, 30), date(2026, 10, 31)

    def test_matches_by_code_and_reports_old_new_values(self):
        previous = [{'SubArea_id': 'A', 'CompanyName': 'old'}, {'SubArea_id': 'B'}, {'SubArea_id': 'D', 'Floor_BI': ' 1 '}]
        current = [{'SubArea_id': 'A', 'CompanyName': 'new'}, {'SubArea_id': 'C'}, {'SubArea_id': 'D', 'Floor_BI': '1', 'Closed_at': 'ignored'}]
        result = compare_space_rows(current, previous)
        self.assertEqual(result['counts'], dict(added=1, removed=1, cancelled=0, changed=1, unchanged=1))
        self.assertEqual(result['changes'][0]['fields'], [{'label': 'ผู้เช่า', 'old': 'old', 'new': 'new'}])
        self.assertEqual(current[0]['CompanyName'], 'new')

    def test_empty_values_zero_and_invalid_keys(self):
        self.assertEqual(compare_space_rows([], [])['changes'], [])
        result = compare_space_rows([{'SubArea_id': 'A', 'Floor_BI': ''}], [{'SubArea_id': 'A', 'Floor_BI': None}])
        self.assertEqual(result['counts']['unchanged'], 1)
        self.assertEqual(compare_space_rows([{'SubArea_id': 'A', 'SubArea_size_meters': 0}], [{'SubArea_id': 'A'}])['counts']['changed'], 1)
        for rows in ([{'SubArea_id': ''}], [{'SubArea_id': 'A'}, {'SubArea_id': ' A '}]):
            with self.assertRaises(SpaceProfileError):
                compare_space_rows(rows, [])

    def test_reads_only_closed_reports_and_rejects_reopened_or_wrong_order(self):
        with patch('meters.services.space_comparison.load_space_period', side_effect=[{'rows': [], 'closed': True}, {'rows': [], 'closed': True}]) as load:
            compare_closed_space_periods(self.latest, self.previous)
        self.assertEqual([c.args[0] for c in load.call_args_list], [self.latest, self.previous])
        self.assertTrue(all(c.kwargs == {'report': True} for c in load.call_args_list))
        with self.assertRaises(SpaceProfileError):
            compare_closed_space_periods(self.previous, self.latest)
        with patch('meters.services.space_comparison.load_space_period', return_value={'rows': [], 'closed': False}):
            with self.assertRaises(SpaceProfileError):
                compare_closed_space_periods(self.latest, self.previous)

    def render_page(self, params, *, closed=None, result=None, error=None, permissions=True, standalone=True):
        request = RequestFactory().get('/', params)
        request.user = MagicMock(username='tester')
        request.session = {'cms_permissions': {'space_profile_view': True} if permissions else {}}
        dates = closed if closed is not None else [self.latest, self.previous]
        with patch('meters.views.space_profile.get_period_navigation', return_value=(date(2026, 12, 31), dates)), \
             patch('meters.views.space_comparison.get_period_navigation', return_value=(date(2026, 12, 31), dates)), \
             patch('meters.views.space_profile.load_space_period', return_value={'rows': [], 'closed': True, 'editable': False}), \
             patch('meters.views.space_comparison.compare_closed_space_periods', return_value=result, side_effect=error) as compare:
            response = space_period_comparison(request) if standalone else space_profile_preview(request)
        return response, compare

    def test_tabs_link_to_standalone_page_without_comparing_inline(self):
        response, compare = self.render_page({'tab': 'history'}, standalone=False)
        compare.assert_not_called()
        self.assertContains(response, 'เปรียบเทียบรอบ')
        self.assertContains(response, reverse('space_period_comparison'))
        for params in ({'tab': 'work', 'compare': '1'}, {'tab': 'history', 'compare': '1', 'period': self.previous.isoformat()}):
            response, compare = self.render_page(params, standalone=False)
            compare.assert_not_called()
            self.assertNotContains(response, 'id="comparison-title"')

    def test_latest_pair_paginates_changes_and_escapes_values(self):
        current = [{'SubArea_id': f'A{i}', 'CompanyName': '<script>new</script>'} for i in range(23)]
        result = compare_space_rows(current, [])
        response, compare = self.render_page({}, result=result)
        compare.assert_called_once_with(self.latest, self.previous)
        self.assertContains(response, 'เพิ่มในรอบล่าสุด')
        self.assertContains(response, 'หน้า 1 / 2')
        self.assertContains(response, 'diff_page=2')
        self.assertContains(response, '&lt;script&gt;new&lt;/script&gt;')
        self.assertNotContains(response, '<script>new</script>')
        self.assertContains(response, 'ปิดรอบแล้วทั้งคู่')
        self.assertContains(response, 'aria-current="page"')
        self.assertNotContains(response, 'id="filter-q"')
        self.assertContains(response, 'data-comparison-open', count=20)
        self.assertContains(response, 'data-comparison-fallback', count=20)
        self.assertContains(response, 'id="comparison-dialog"', count=1)
        self.assertContains(response, 'space_comparison.js')
        self.assertContains(response, 'รอบก่อน')
        self.assertContains(response, 'รอบล่าสุด')

    def test_first_round_empty_result_and_database_error(self):
        response, compare = self.render_page({'tab': 'history', 'compare': '1'}, closed=[self.latest])
        compare.assert_not_called()
        self.assertContains(response, 'ยังไม่มีรอบก่อนสำหรับเปรียบเทียบ')
        response, _ = self.render_page({'tab': 'history', 'compare': '1'}, result=compare_space_rows([], []))
        self.assertContains(response, 'ไม่พบการเปลี่ยนแปลงจากรอบก่อน')
        response, _ = self.render_page({'tab': 'history', 'compare': '1'}, error=RuntimeError('private database detail'))
        self.assertContains(response, 'ไม่สามารถเปรียบเทียบข้อมูลได้')
        self.assertNotContains(response, 'private database detail')

    def test_denied_permission_does_not_compare(self):
        response, compare = self.render_page({'tab': 'history', 'compare': '1'}, permissions=False)
        self.assertEqual(response.status_code, 404)
        compare.assert_not_called()

    def test_route_reuses_permission_and_rejects_post(self):
        url = reverse('space_period_comparison')
        self.assertEqual(resolve(url).func, space_period_comparison)
        self.assertEqual(URL_PERMISSION_MAP['space_period_comparison'], 'space_profile_view')
        with patch('meters.views.space_comparison.get_period_navigation') as load:
            self.assertEqual(space_period_comparison(RequestFactory().post(url)).status_code, 405)
        load.assert_not_called()

    def test_navigation_error_does_not_expose_database_detail(self):
        request = RequestFactory().get('/')
        request.user = MagicMock(username='tester')
        request.session = {'cms_permissions': {'space_profile_view': True}}
        with patch('meters.views.space_comparison.get_period_navigation', side_effect=RuntimeError('private connection detail')):
            response = space_period_comparison(request)
        self.assertContains(response, 'ไม่สามารถเปรียบเทียบข้อมูลได้')
        self.assertNotContains(response, 'private connection detail')

    def test_search_and_kind_filter_keep_counts_for_whole_period(self):
        result = compare_space_rows([
            {'SubArea_id': 'NEW', 'SubArea_name': 'New shop'},
            {'SubArea_id': 'EDIT', 'SubArea_name': 'Edited shop', 'Floor_BI': '2'},
            {'SubArea_id': 'SAME', 'SubArea_name': 'Same shop'},
        ], [
            {'SubArea_id': 'EDIT', 'SubArea_name': 'Edited shop', 'Floor_BI': '1'},
            {'SubArea_id': 'SAME', 'SubArea_name': 'Same shop'},
        ])
        response, _ = self.render_page({'kind': 'changed', 'q': 'edited SHOP'}, result=result)
        self.assertContains(response, 'data-code="EDIT"')
        self.assertNotContains(response, 'data-code="NEW"')
        self.assertNotContains(response, 'เรียงตามรหัสพื้นที่')
        self.assertContains(response, 'กำลังแสดง')
        self.assertContains(response, 'name="kind" value="changed"')
        response, _ = self.render_page({'kind': 'unchanged'}, result=result)
        self.assertContains(response, 'Same shop')
        self.assertNotContains(response, 'data-comparison-open')
        self.assertNotContains(response, 'เรียงตามรหัสพื้นที่')

    def test_search_pagination_preserves_filters(self):
        result = compare_space_rows([{'SubArea_id': f'A{i:02}', 'SubArea_name': 'shop'} for i in range(25)], [])
        response, _ = self.render_page({'kind': 'added', 'q': 'shop'}, result=result)
        self.assertContains(response, 'kind=added&amp;q=shop&amp;diff_page=2')
        response, _ = self.render_page({'kind': 'added', 'q': 'missing'}, result=result)
        self.assertContains(response, 'ไม่พบรายการตรงกับตัวกรอง')

    def test_invalid_filter_stops_before_database_read(self):
        for params in ({'kind': 'invalid'}, {'q': 'x' * 201}):
            request = RequestFactory().get('/', params)
            request.session = {'cms_permissions': {'space_profile_view': True}}
            request.user = MagicMock(username='tester')
            with patch('meters.views.space_comparison.get_period_navigation') as nav:
                response = space_period_comparison(request)
            nav.assert_not_called()
            self.assertContains(response, 'กรุณาตรวจสอบประเภทการเปลี่ยนแปลง')
