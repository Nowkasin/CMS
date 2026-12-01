from datetime import date
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase

from meters.forms import SpaceDetailsForm
from meters.services.business_types import fetch_business_types
from meters.views.space_profile import space_profile_preview


class BusinessTypesTests(SimpleTestCase):
    def setUp(self):
        objectives_patch = patch('meters.views.space_profile.fetch_space_objectives', return_value=['purpose'])
        objectives_patch.start()
        self.addCleanup(objectives_patch.stop)

    def test_master_reads_active_names_and_removes_duplicates_and_blanks(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchall.return_value = [
            (' retail ',), ('retail',), ('food',), (None,), (' ',), ('x' * 256,),
        ]
        with patch('meters.services.business_types.get_db_connection', return_value=conn):
            self.assertEqual(fetch_business_types(), ['food', 'retail'])
        sql, value = conn.cursor.return_value.execute.call_args.args
        self.assertIn('dbo.Contract_type_contract_bi_ms', sql)
        self.assertIn('WHERE UseOrNot = ?', sql)
        self.assertEqual(value, '1')
        conn.close.assert_called_once()
        conn.commit.assert_not_called()

    def test_master_error_closes_connection(self):
        conn = MagicMock()
        conn.cursor.return_value.execute.side_effect = RuntimeError('unavailable')
        with patch('meters.services.business_types.get_db_connection', return_value=conn):
            with self.assertRaises(RuntimeError):
                fetch_business_types()
        conn.close.assert_called_once()

    def test_choices_preserve_legacy_and_cancellation(self):
        form = SpaceDetailsForm()
        form.set_business_types(['retail', 'ยกเลิก'], ' legacy ')
        choices = list(form.fields['business_type'].widget.choices)
        self.assertIn(('legacy', 'legacy (ค่าเดิม)'), choices)
        self.assertEqual(choices.count(('ยกเลิก', 'ยกเลิก')), 1)
        self.assertEqual(choices[0][0], '')

    def render_detail(self, *, closed=False, lookup_error=False):
        period = date(2026, 10, 31)
        row = {'SubArea_id': 'A1', 'Business_Types_BI': ' legacy '}
        request = RequestFactory().get('/', {'month': 10, 'year': 2569})
        request.session = {'cms_permissions': {'space_profile_view': True}}
        request.user = MagicMock(username='tester')
        with patch('meters.views.space_profile.get_period_navigation', return_value=(period, [period] if closed else [])), \
             patch('meters.views.space_profile.load_space_period', return_value={
                 'rows': [row], 'closed': closed, 'editable': not closed,
             }), \
             patch('meters.views.space_profile.fetch_business_types', return_value=['retail'],
                   side_effect=RuntimeError('secret info') if lookup_error else None) as lookup:
            response = space_profile_preview(request, subarea_id='A1')
        return response, lookup

    def test_edit_dropdown_selects_trimmed_legacy_value_and_master_options(self):
        response, lookup = self.render_detail()
        lookup.assert_called_once()
        self.assertContains(response, 'data-custom-select-label="ประเภทธุรกิจ"')
        self.assertContains(response, '<option value="legacy" selected>legacy (ค่าเดิม)</option>', html=True)
        self.assertContains(response, '<option value="retail">retail</option>', html=True)

    def test_lookup_failure_keeps_existing_value_without_exposing_error(self):
        response, _ = self.render_detail(lookup_error=True)
        self.assertContains(response, 'โหลดตัวเลือกเพิ่มเติมไม่สำเร็จ')
        self.assertContains(response, '<option value="legacy" selected>legacy (ค่าเดิม)</option>', html=True)
        self.assertNotContains(response, 'secret info')

    def test_history_does_not_depend_on_master(self):
        response, lookup = self.render_detail(closed=True)
        lookup.assert_not_called()
        self.assertContains(response, '<fieldset disabled')
        self.assertContains(response, 'legacy (ค่าเดิม)')
