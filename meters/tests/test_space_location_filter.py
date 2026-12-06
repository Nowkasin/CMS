from datetime import date
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from django.test import RequestFactory, SimpleTestCase

from meters.forms import SpaceFilterForm
from meters.services.space_profile import filter_space_rows, space_filter_options
from meters.views.space_profile import space_profile_preview


def make_rows():
    return [
        {'SubArea_id': 'A1', 'Memo_Location': 'ชลประทาน', 'Business_Types_BI': 'อาหาร'},
        {'SubArea_id': 'A2', 'Memo_Location': 'องครักษ์', 'Business_Types_BI': 'อาหาร'},
        {'SubArea_id': 'A3', 'Memo_Location': 'ประสานมิตร', 'Business_Types_BI': 'หนังสือ'},
        {'SubArea_id': 'A4', 'Memo_Location': None, 'Business_Types_BI': 'อาหาร'},
    ]


class LocationMultiFilterServiceTests(SimpleTestCase):
    def test_any_selected_location_matches(self):
        rows = make_rows()
        self.assertEqual(filter_space_rows(rows, {'location': ['value:ชลประทาน', 'value:องครักษ์']}), rows[:2])
        self.assertEqual(filter_space_rows(rows, {'location': ['missing']}), rows[3:])
        self.assertEqual(filter_space_rows(rows, {'location': []}), rows)

    def test_locations_combine_with_other_filters(self):
        rows = make_rows()
        self.assertEqual(filter_space_rows(rows, {
            'location': ['value:องครักษ์', 'value:ประสานมิตร'], 'business': 'value:อาหาร',
        }), rows[1:2])

    def test_single_value_filters_still_work(self):
        rows = make_rows()
        self.assertEqual(filter_space_rows(rows, {'location': 'value:ชลประทาน'}), rows[:1])


class LocationMultiFilterFormTests(SimpleTestCase):
    def test_accepts_several_known_locations_and_drops_all_choice(self):
        options = space_filter_options(make_rows())
        form = SpaceFilterForm({'location': ['value:ชลประทาน', 'missing']}, options=options)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['location'], ['value:ชลประทาน', 'missing'])
        self.assertNotIn('', [value for value, _ in form.fields['location'].choices])
        self.assertIn('', [value for value, _ in form.fields['business'].choices])

    def test_rejects_location_not_in_period(self):
        form = SpaceFilterForm({'location': ['value:ไม่มีจริง']}, options=space_filter_options(make_rows()))
        self.assertFalse(form.is_valid())
        self.assertIn('location', form.errors)


class LocationMultiFilterViewTests(SimpleTestCase):
    def request(self, params, method='get'):
        request = getattr(RequestFactory(), method)('/', params)
        request.session = {'cms_permissions': {'space_profile_view': True}}
        request.user = MagicMock(username='tester')
        return request

    def render_history(self, params, rows):
        day = date(2026, 10, 31)
        request = self.request({'tab': 'history', 'period': day.isoformat(), **params})
        with patch('meters.views.space_profile.get_period_navigation', return_value=(date(2026, 12, 31), [day])), \
                patch('meters.views.space_profile.load_space_period', return_value={'rows': rows, 'closed': True, 'editable': False}):
            return space_profile_preview(request)

    def test_list_filters_by_several_locations_and_keeps_them_in_links(self):
        rows = [{**make_rows()[i % 3], 'SubArea_id': f'B{i:02}'} for i in range(45)]
        response = self.render_history({'location': ['value:ชลประทาน', 'value:องครักษ์']}, rows)
        body = response.content.decode()
        self.assertIn('พบ 30 จาก 45 รายการ', body)
        self.assertIn('name="location" multiple', body)
        self.assertIn('<option value="value:ชลประทาน" selected>', body)
        self.assertIn('<option value="value:องครักษ์" selected>', body)
        self.assertNotIn('<option value="value:ประสานมิตร" selected>', body)
        next_link = body.split('ถัดไป')[0].rsplit('href="?', 1)[1].split('"')[0].replace('&amp;', '&')
        self.assertEqual(parse_qs(next_link)['location'], ['value:ชลประทาน', 'value:องครักษ์'])
        self.assertEqual(parse_qs(next_link)['page'], ['2'])

    def test_saving_details_keeps_all_locations_in_redirect(self):
        day = date(2026, 12, 31)
        request = self.request({'action': 'save', 'month': 12, 'year': 2569,
                                'location': ['value:ชลประทาน', 'missing'],
                                'floor': '1', 'products': 'กาแฟ', 'business_type': 'อาหาร',
                                'shop_name': 'Cafe', 'purpose': 'ขายอาหาร'}, 'post')
        with patch('meters.views.space_profile.get_period_navigation', return_value=(day, [])), \
                patch('meters.views.space_profile.save_space_details') as save:
            response = space_profile_preview(request, subarea_id='A1')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(parse_qs(urlsplit(response.url).query)['location'], ['value:ชลประทาน', 'missing'])
        save.assert_called_once()
