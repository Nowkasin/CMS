from datetime import date
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase

from meters.forms import SpaceDetailsForm
from meters.services.space_comparison import compare_space_rows
from meters.services.space_dashboard import grouped_spaces, summarize_spaces
from meters.services.space_detail_options import fetch_space_detail_suggestions
from meters.services import space_profile as space_service
from meters.services.space_profile import (
    FILL_STATUS_COMPLETE, FILL_STATUS_TEMPORARY, TEMPORARY_VALUE, filter_space_rows, space_fill_status,
)
from meters.views.space_profile import space_profile_preview


class SuggestionServiceTests(SimpleTestCase):
    def test_values_are_trimmed_unique_bounded_and_skip_special(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchall.return_value = [
            (' retail ', ' food '), ('retail', 'office'), (None, None), (' ', ''), ('re  tail', 'of fice'),
            ('x' * 256, 'ยกเลิก'), (TEMPORARY_VALUE, TEMPORARY_VALUE), ('Bank', 'food'),
        ]
        with patch('meters.services.space_detail_options.get_db_connection', return_value=conn):
            result = fetch_space_detail_suggestions()
        self.assertEqual(result, {'business_type': ['Bank', 're tail', 'retail'], 'purpose': ['food', 'of fice', 'office']})
        sql = conn.cursor.return_value.execute.call_args.args[0]
        self.assertIn('dbo.Contract_Location_Input', sql)
        self.assertIn('dbo.Contract_Location_Snapshot', sql)
        # เฉพาะรอบปิดล่าสุด ไม่ใช่ทุกรอบ เพื่อให้ค่าที่แก้แล้วหายจากรายการ
        self.assertIn("MAX(p.Period_date)", sql)
        self.assertIn("Period_status = 'CLOSED'", sql)
        self.assertNotIn('_bi_ms', sql)
        conn.close.assert_called_once()
        conn.commit.assert_not_called()

    def test_empty_and_database_error_close_connection(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchall.return_value = []
        with patch('meters.services.space_detail_options.get_db_connection', return_value=conn):
            self.assertEqual(fetch_space_detail_suggestions(), {'business_type': [], 'purpose': []})
            conn.cursor.return_value.execute.side_effect = RuntimeError('private')
            with self.assertRaises(RuntimeError):
                fetch_space_detail_suggestions()
        self.assertEqual(conn.close.call_count, 2)


class SuggestionChoicesTests(SimpleTestCase):
    def test_choices_keep_legacy_and_special_values_once(self):
        form = SpaceDetailsForm()
        form.set_suggestions('business_type', ['retail', 'ยกเลิก', TEMPORARY_VALUE], ' legacy ')
        choices = list(form.fields['business_type'].widget.choices)
        self.assertEqual(choices[0][0], '')
        self.assertIn(('legacy', 'legacy (ค่าเดิม)'), choices)
        self.assertEqual(choices[-2:], [(TEMPORARY_VALUE, TEMPORARY_VALUE), ('ยกเลิก', 'ยกเลิก')])
        self.assertEqual(choices.count(('ยกเลิก', 'ยกเลิก')), 1)

    def test_business_type_and_purpose_collapse_repeated_spaces(self):
        data = dict(floor='1', products='p', business_type='  ร้าน   กาแฟ ', shop_name='s', purpose='จำหน่าย  อาหาร')
        form = SpaceDetailsForm(data)
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['business_type'], 'ร้าน กาแฟ')
        self.assertEqual(form.cleaned_data['purpose'], 'จำหน่าย อาหาร')
        self.assertFalse(SpaceDetailsForm({**data, 'business_type': '   '}).is_valid())

    def test_new_value_outside_list_is_valid_but_length_still_checked(self):
        data = dict(floor='1', products='p', business_type='ร้านใหม่', shop_name='s', purpose='ใหม่')
        self.assertTrue(SpaceDetailsForm(data).is_valid())
        self.assertFalse(SpaceDetailsForm({**data, 'purpose': 'x' * 256}).is_valid())
        self.assertFalse(SpaceDetailsForm({**data, 'business_type': ''}).is_valid())


class SuggestionViewTests(SimpleTestCase):
    def render_detail(self, *, closed=False, error=False, payload=None):
        period = date(2026, 11, 30)
        row = {'SubArea_id': 'A1', 'Business_Types_BI': ' legacy ', 'Objective_Desc_BI': ' old purpose '}
        factory = RequestFactory()
        request = factory.post('/', payload) if payload else factory.get('/')
        request.session = {'cms_permissions': {'space_profile_view': True}}
        request.user = MagicMock(username='tester')
        with patch('meters.views.space_profile.get_period_navigation', return_value=(period, [period] if closed else [])), \
             patch('meters.views.space_profile.load_space_period',
                   return_value={'rows': [row], 'closed': closed, 'editable': not closed}), \
             patch('meters.views.space_profile.fetch_space_detail_suggestions',
                   return_value={'business_type': ['retail'], 'purpose': ['food']},
                   side_effect=RuntimeError('private') if error else None) as lookup:
            response = space_profile_preview(request, subarea_id='A1')
        return response, lookup

    def test_detail_offers_previous_values_legacy_and_special(self):
        response, lookup = self.render_detail()
        lookup.assert_called_once()
        self.assertContains(response, 'data-space-combobox-allow-new', count=2)
        self.assertContains(response, '<option value="retail">retail</option>', html=True)
        self.assertContains(response, '<option value="food">food</option>', html=True)
        self.assertContains(response, '<option value="legacy" selected>legacy (ค่าเดิม)</option>', html=True)
        self.assertContains(response, '<option value="old purpose" selected>old purpose (ค่าเดิม)</option>', html=True)
        self.assertContains(response, f'<option value="{TEMPORARY_VALUE}">{TEMPORARY_VALUE}</option>', html=True, count=2)

    def test_history_does_not_query_suggestions(self):
        response, lookup = self.render_detail(closed=True)
        lookup.assert_not_called()
        self.assertContains(response, '<fieldset disabled')
        self.assertContains(response, 'old purpose (ค่าเดิม)')

    def test_lookup_failure_keeps_values_and_hides_private_error(self):
        response, _ = self.render_detail(error=True)
        self.assertContains(response, 'โหลดค่าที่เคยกรอกไม่สำเร็จ')
        self.assertContains(response, 'legacy (ค่าเดิม)')
        self.assertNotContains(response, 'private')

    def test_save_accepts_new_value_without_loading_suggestions(self):
        payload = dict(action='save', floor='1', products='p', business_type='ร้านใหม่', shop_name='s', purpose='ใหม่')
        with patch('meters.views.space_profile.save_space_details') as save:
            response, lookup = self.render_detail(payload=payload)
        self.assertEqual(response.status_code, 302)
        details = save.call_args.args[2]
        self.assertEqual(details['Business_Types_BI'], 'ร้านใหม่')
        self.assertEqual(details['Objective_Desc_BI'], 'ใหม่')
        lookup.assert_not_called()


class TemporaryStatusTests(SimpleTestCase):
    temporary = {'Floor_BI': '-', 'Shop_Sell_BI': TEMPORARY_VALUE, 'Business_Types_BI': TEMPORARY_VALUE,
                 'Shop_name_BI': TEMPORARY_VALUE, 'Objective_Desc_BI': f' {TEMPORARY_VALUE} '}

    def test_status_needs_all_four_rule_fields(self):
        self.assertEqual(space_fill_status(self.temporary), FILL_STATUS_TEMPORARY)
        partial = {**self.temporary, 'Shop_name_BI': 'ร้าน A'}
        self.assertEqual(space_fill_status(partial), FILL_STATUS_COMPLETE)

    def rows(self):
        return [{'SubArea_id': 'T1', 'Status_Area': 'เช่าอยู่', **self.temporary},
                {'SubArea_id': 'C1', 'Status_Area': 'ว่าง', **dict.fromkeys(self.temporary, 'ยกเลิก')},
                {'SubArea_id': 'A1', 'Status_Area': 'เช่าอยู่', **dict.fromkeys(self.temporary, 'x')}]

    def test_history_hides_temporary_until_chip_selected(self):
        rows = self.rows()
        self.assertEqual([r['SubArea_id'] for r in filter_space_rows(rows, {'fill_status': FILL_STATUS_TEMPORARY})], ['T1'])
        self.assertEqual([r['SubArea_id'] for r in filter_space_rows(rows, {}, include_cancelled=False)], ['A1'])
        # แท็บจัดทำข้อมูลยังแสดงทุกรายการ
        self.assertEqual(len(filter_space_rows(rows, {})), 3)

    def test_dashboard_excludes_temporary_like_cancelled(self):
        summary = summarize_spaces(self.rows())
        self.assertEqual((summary['total'], summary['occupied'], summary['vacant']), (1, 1, 0))
        labels = [group['label'] for group in grouped_spaces(self.rows(), ('Business_Types_BI',))]
        self.assertEqual(labels, ['x'])

    def test_report_period_filters_temporary_even_if_view_not_updated(self):
        conn = MagicMock()
        cursor = conn.cursor.return_value
        view_rows = [r for r in self.rows() if r['SubArea_id'] != 'C1']  # View เดิมยังคืนรายวัน/ชั่วคราว
        with patch.object(space_service, 'get_db_connection', return_value=conn),              patch.object(space_service, '_period_status', return_value='CLOSED'),              patch.object(space_service, '_rows', return_value=view_rows),              patch.object(space_service, '_snapshot_rows', return_value=self.rows()):
            period = space_service.load_space_period(date(2026, 11, 30), report=True)
        self.assertEqual([r['SubArea_id'] for r in period['rows']], ['A1'])
        self.assertEqual(sorted(r['SubArea_id'] for r in period['cancelled_rows']), ['C1', 'T1'])
        self.assertEqual(period['cancelled_count'], 2)

    def test_comparison_counts_new_temporary_as_change_not_cancel(self):
        before = [{'SubArea_id': 'T1', 'Shop_name_BI': 'ร้าน A'}, {'SubArea_id': 'C1', 'Shop_name_BI': 'ร้าน B'}]
        hidden = [{'SubArea_id': 'T1', **self.temporary},
                  {'SubArea_id': 'C1', **dict.fromkeys(self.temporary, 'ยกเลิก')}]
        result = compare_space_rows([], before, hidden)
        kinds = {change['code']: change['kind'] for change in result['changes']}
        self.assertEqual(kinds, {'T1': 'changed', 'C1': 'cancelled'})

    def test_list_shows_temporary_chip_count_and_badge(self):
        period = date(2026, 11, 30)
        request = RequestFactory().get('/')
        request.session = {'cms_permissions': {'space_profile_view': True}}
        request.user = MagicMock(username='tester')
        rows = [{'SubArea_id': 'T1', **self.temporary}, {'SubArea_id': 'A2', **dict.fromkeys(self.temporary, 'x')}]
        with patch('meters.views.space_profile.get_period_navigation', return_value=(period, [])), \
             patch('meters.views.space_profile.load_space_period',
                   return_value={'rows': rows, 'closed': False, 'editable': True}):
            response = space_profile_preview(request)
        body = response.content.decode()
        self.assertIn('fill_status=temporary', body)
        self.assertIn(f'{TEMPORARY_VALUE} 1', ' '.join(body.split()))
        self.assertIn(f'text-slate-700">{TEMPORARY_VALUE}</span>', body)
