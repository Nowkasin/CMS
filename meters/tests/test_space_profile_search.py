from datetime import date
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from django.test import RequestFactory, SimpleTestCase

from meters.forms import SpaceFilterForm
from meters.services.space_profile import filter_space_rows, space_filter_options
from meters.views.space_profile import space_profile_preview


class SpaceProfileSearchTests(SimpleTestCase):
    def rows(self):
        return [
            {'SubArea_id': 'A1', 'SubArea_name': 'โรงอาหาร', 'CompanyName': 'สมชาย',
             'Contract_code': 'C1/2569', 'Shop_name_BI': 'Cafe', 'Business_Types_BI': 'อาหาร'},
            {'SubArea_id': 'A2', 'SubArea_name': None, 'CompanyName': 'สมชาย',
             'Shop_name_BI': 'ร้านหนังสือ', 'Business_Types_BI': 'หนังสือ'},
        ]

    def test_search_combines_words_fields_and_dropdowns(self):
        rows = self.rows()
        self.assertEqual(filter_space_rows(rows, {'q': '  cAfE   สมชาย  ', 'business': 'value:อาหาร'}), rows[:1])
        self.assertEqual(filter_space_rows(rows, {'q': 'C1/2569'}), rows[:1])
        self.assertEqual(filter_space_rows(rows, {'q': 'สมชาย', 'business': 'value:หนังสือ'}), rows[1:])
        self.assertEqual(filter_space_rows(rows, {'q': '%'}), [])
        self.assertEqual(filter_space_rows(rows, {'q': 'missing'}), [])
        self.assertEqual(filter_space_rows(rows, {'q': '   '}), rows)
        self.assertEqual(filter_space_rows([], {'q': 'cafe'}), [])

    def test_search_length_is_validated(self):
        form = SpaceFilterForm({'q': 'x' * 201}, options=space_filter_options([]))
        self.assertFalse(form.is_valid())
        self.assertIn('q', form.errors)

    def request(self, params, method='get'):
        request = getattr(RequestFactory(), method)('/', params)
        request.session = {'cms_permissions': {'space_profile_view': True}}
        request.user = MagicMock(username='tester')
        return request

    def test_history_search_filters_before_pagination_and_keeps_links(self):
        day = date(2026, 10, 31)
        rows = [{**self.rows()[0], 'SubArea_id': f'A{i:02}'} for i in range(22)] + [self.rows()[1]]
        request = self.request({'tab': 'history', 'period': day.isoformat(), 'q': 'cafe'})
        with patch('meters.views.space_profile.get_period_navigation', return_value=(date(2026, 11, 30), [day])), patch('meters.views.space_profile.load_space_period', return_value={'rows': rows, 'closed': True, 'editable': False}):
            response = space_profile_preview(request)
        self.assertContains(response, 'พบ 22 จาก 23 รายการ')
        self.assertContains(response, 'q=cafe&amp;page=2')
        self.assertContains(response, 'value="cafe"')
        self.assertNotContains(response, 'ร้านหนังสือ')

    def test_saving_details_keeps_search_in_redirect(self):
        day = date(2026, 10, 31)
        request = self.request({'action': 'save', 'month': 10, 'year': 2569, 'q': 'cafe',
                                'floor': '1', 'products': 'กาแฟ', 'business_type': 'อาหาร',
                                'shop_name': 'Cafe', 'purpose': 'ขายอาหาร'}, 'post')
        with patch('meters.views.space_profile.get_period_navigation', return_value=(day, [])), patch('meters.views.space_profile.save_space_details') as save:
            response = space_profile_preview(request, subarea_id='A1')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(parse_qs(urlsplit(response.url).query)['q'], ['cafe'])
        save.assert_called_once()
