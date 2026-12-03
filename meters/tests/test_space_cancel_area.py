from datetime import date
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from django.test import RequestFactory, SimpleTestCase

from meters.services.space_profile import DETAIL_FIELDS, SpaceProfileError, cancelled_space_details
from meters.views.space_profile import space_profile_preview

DAY = date(2026, 12, 31)
CANCELLED = {field: 'ยกเลิก' for field in DETAIL_FIELDS}


def make_request(params, method='get'):
    request = getattr(RequestFactory(), method)('/', params)
    request.session = {'cms_permissions': {'space_profile_view': True}}
    request.user = MagicMock(username='tester')
    request.user.get_username.return_value = 'tester'
    return request


def open_period(rows):
    return patch('meters.views.space_profile.get_period_navigation', return_value=(DAY, [])), \
        patch('meters.views.space_profile.load_space_period', return_value={'rows': rows, 'closed': False, 'editable': True})


class CancelAreaServiceTests(SimpleTestCase):
    def test_all_five_details_are_cancelled(self):
        self.assertEqual(cancelled_space_details(), CANCELLED)


class CancelAreaSaveTests(SimpleTestCase):
    def post(self, extra):
        return make_request({'action': 'save', 'month': 12, 'year': 2569, 'location': ['value:องครักษ์'], **extra}, 'post')

    def test_cancel_saves_cancelled_values_and_ignores_typed_fields(self):
        request = self.post({'cancel_area': '1', 'floor': '3', 'shop_name': 'ร้านเดิม'})
        with patch('meters.views.space_profile.get_period_navigation', return_value=(DAY, [])), \
                patch('meters.views.space_profile.save_space_details') as save:
            response = space_profile_preview(request, subarea_id='AA6-A2')
        save.assert_called_once_with(DAY, 'AA6-A2', CANCELLED, 'tester')
        self.assertEqual(response.status_code, 302)
        query = parse_qs(urlsplit(response.url).query)
        self.assertEqual(query['result'], ['cancel_area'])
        self.assertEqual(query['area'], ['AA6-A2'])
        self.assertEqual(query['location'], ['value:องครักษ์'])

    def test_cancel_works_with_empty_detail_fields(self):
        with patch('meters.views.space_profile.get_period_navigation', return_value=(DAY, [])), \
                patch('meters.views.space_profile.save_space_details') as save:
            response = space_profile_preview(self.post({'cancel_area': '1'}), subarea_id='AA6-A2')
        self.assertEqual(response.status_code, 302)
        save.assert_called_once()

    def test_normal_save_still_requires_fields(self):
        nav, load = open_period([{'SubArea_id': 'AA6-A2'}])
        with nav, load, patch('meters.views.space_profile.save_space_details') as save:
            response = space_profile_preview(self.post({}), subarea_id='AA6-A2')
        save.assert_not_called()
        self.assertEqual(response.status_code, 200)

    def test_cancel_rejected_by_service_shows_error_without_redirect(self):
        nav, load = open_period([{'SubArea_id': 'AA6-A2'}])
        with nav, load, patch('meters.views.space_profile.save_space_details',
                              side_effect=SpaceProfileError('ไม่พบพื้นที่ที่เลือกในรอบนี้')):
            response = space_profile_preview(self.post({'cancel_area': '1'}), subarea_id='AA6-A2')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'ไม่พบพื้นที่ที่เลือกในรอบนี้')

    def test_cancel_database_error_shows_generic_message(self):
        nav, load = open_period([{'SubArea_id': 'AA6-A2'}])
        with nav, load, patch('meters.views.space_profile.save_space_details', side_effect=RuntimeError('db')):
            response = space_profile_preview(self.post({'cancel_area': '1'}), subarea_id='AA6-A2')
        self.assertContains(response, 'บันทึกไม่สำเร็จ กรุณาลองใหม่อีกครั้ง')


class CancelAreaPageTests(SimpleTestCase):
    def render_detail(self, row, editable=True):
        nav = patch('meters.views.space_profile.get_period_navigation', return_value=(DAY, []))
        load = patch('meters.views.space_profile.load_space_period',
                     return_value={'rows': [row], 'closed': not editable, 'editable': editable})
        with nav, load, patch('meters.views.space_profile.fetch_business_types', return_value=[]), \
                patch('meters.views.space_profile.fetch_space_objectives', return_value=[]):
            return space_profile_preview(make_request({'month': 12, 'year': 2569}), subarea_id=row['SubArea_id'])

    def test_button_opens_danger_confirm_in_separate_form(self):
        body = self.render_detail({'SubArea_id': 'AA6-A2', 'Floor_BI': '1'}).content.decode()
        self.assertIn('form="cancel-area-form"', body)
        self.assertIn('id="cancel-area-form"', body)
        form = body.split('id="cancel-area-form"', 1)[1].split('</form>', 1)[0]
        self.assertIn('data-confirm-danger', form)
        self.assertIn('ยืนยันยกเลิกพื้นที่ AA6-A2', form)
        self.assertIn('name="cancel_area" value="1"', form)
        self.assertIn('name="action" value="save"', form)
        self.assertNotIn('name="floor"', form)

    def test_already_cancelled_area_hides_button(self):
        body = self.render_detail({'SubArea_id': 'AA6-A2', **CANCELLED}).content.decode()
        self.assertNotIn('cancel-area-form', body)
        self.assertIn('พื้นที่นี้ถูกยกเลิกแล้ว', body)

    def test_read_only_period_hides_button(self):
        body = self.render_detail({'SubArea_id': 'AA6-A2'}, editable=False).content.decode()
        self.assertNotIn('cancel-area-form', body)

    def render_history(self, params):
        history_day = date(2026, 10, 31)
        rows = [{'SubArea_id': 'A1', 'Memo_Location': 'องครักษ์', 'Floor_BI': '1', 'Shop_Sell_BI': 'กาแฟ',
                 'Business_Types_BI': 'อาหาร', 'Shop_name_BI': 'ร้าน', 'Objective_Desc_BI': 'ขาย'},
                {'SubArea_id': 'A2', 'Memo_Location': 'ชลประทาน'}]
        cancelled = [{'SubArea_id': 'C1', 'SubArea_name': 'ร้านที่เลิก', 'Memo_Location': 'องครักษ์', **CANCELLED},
                     {'SubArea_id': 'C2', 'Memo_Location': 'ชลประทาน', **CANCELLED}]
        with patch('meters.views.space_profile.get_period_navigation', return_value=(DAY, [history_day])), \
                patch('meters.views.space_profile.load_space_period',
                      return_value={'rows': rows, 'closed': True, 'editable': False,
                                    'cancelled_rows': cancelled, 'cancelled_count': 2}):
            return space_profile_preview(make_request({'tab': 'history', 'period': history_day.isoformat(), **params}))

    def test_history_hides_cancelled_but_counts_them_as_a_link(self):
        body = self.render_history({}).content.decode()
        self.assertIn('พบ 2 จาก 4 รายการ', body)
        self.assertIn('ยกเลิก 2', body)
        self.assertIn('fill_status=cancelled', body)
        self.assertNotIn('ร้านที่เลิก', body)
        self.assertIn('ทั้งหมด (ไม่รวมยกเลิก)', body)

    def test_history_cancelled_filter_lists_them_and_combines_with_location(self):
        body = self.render_history({'fill_status': 'cancelled', 'location': ['value:องครักษ์']}).content.decode()
        self.assertIn('รายการพื้นที่ที่ยกเลิก', body)
        self.assertIn('พบ 1 จาก 4 รายการ', body)
        self.assertIn('ร้านที่เลิก', body)
        self.assertNotIn('>C2<', body)
        self.assertIn('rounded-full bg-red-50 px-2.5 py-1 text-xs font-semibold text-red-700">ยกเลิก</span>', body)

    def test_cancelled_detail_opens_from_history(self):
        history_day = date(2026, 10, 31)
        with patch('meters.views.space_profile.get_period_navigation', return_value=(DAY, [history_day])), \
                patch('meters.views.space_profile.load_space_period',
                      return_value={'rows': [], 'closed': True, 'editable': False,
                                    'cancelled_rows': [{'SubArea_id': 'C1', **CANCELLED}], 'cancelled_count': 1}):
            response = space_profile_preview(make_request({'tab': 'history', 'period': history_day.isoformat()}), subarea_id='C1')
        self.assertContains(response, 'รายละเอียดพื้นที่ C1')
        self.assertNotContains(response, 'ไม่พบพื้นที่ที่เลือกในรอบนี้')

    def test_work_tab_separates_cancelled_from_complete(self):
        rows = [{'SubArea_id': 'A1', **CANCELLED},
                {'SubArea_id': 'A2', 'Floor_BI': '1', 'Shop_Sell_BI': 'x', 'Business_Types_BI': 'x',
                 'Shop_name_BI': 'x', 'Objective_Desc_BI': 'x'},
                {'SubArea_id': 'A3'}]
        nav, load = open_period(rows)
        with nav, load:
            body = space_profile_preview(make_request({})).content.decode()
        self.assertIn('พบ 3 จาก 3 รายการ', body)
        self.assertIn('กรอกครบ 1', body)
        self.assertIn('ยังไม่ครบ 1', body)
        self.assertIn('ยกเลิก 1', body)
        self.assertNotIn('ไม่รวมยกเลิก', body)
        nav, load = open_period(rows)
        with nav, load:
            body = space_profile_preview(make_request({'fill_status': 'cancelled'})).content.decode()
        self.assertIn('พบ 1 จาก 3 รายการ', body)

    def test_invalid_fill_status_is_rejected(self):
        nav, load = open_period([{'SubArea_id': 'A1'}])
        with nav, load:
            response = space_profile_preview(make_request({'fill_status': 'oops'}))
        self.assertContains(response, 'ค่าตัวกรองไม่อยู่ในรอบข้อมูลนี้')

    def test_list_shows_cancelled_message(self):
        nav, load = open_period([{'SubArea_id': 'AA6-A2'}])
        with nav, load:
            response = space_profile_preview(make_request({'result': 'cancel_area', 'area': 'AA6-A2'}))
        self.assertContains(response, 'ยกเลิกพื้นที่ AA6-A2 เรียบร้อยแล้ว')
