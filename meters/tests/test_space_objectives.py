from datetime import date
from unittest.mock import MagicMock, patch

from django.test import RequestFactory, SimpleTestCase

from meters.forms import SpaceDetailsForm
from meters.services.space_objectives import fetch_space_objectives
from meters.views.space_profile import space_profile_preview


class SpaceObjectivesTests(SimpleTestCase):
    def test_active_names_are_trimmed_unique_and_bounded(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchall.return_value = [(' food ',), ('food',), ('office',), (None,), (' ',), ('x' * 256,)]
        with patch('meters.services.space_objectives.get_db_connection', return_value=conn):
            self.assertEqual(fetch_space_objectives(), ['food', 'office'])
        sql, active = conn.cursor.return_value.execute.call_args.args
        self.assertIn('dbo.Contract_objective_bi_ms', sql)
        self.assertIn('SELECT Objective_description_bi', sql)
        self.assertIn('WHERE UseOrNot = ?', sql)
        self.assertEqual(active, '1')
        conn.close.assert_called_once()
        conn.commit.assert_not_called()

    def test_empty_and_database_error(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchall.return_value = []
        with patch('meters.services.space_objectives.get_db_connection', return_value=conn):
            self.assertEqual(fetch_space_objectives(), [])
            conn.cursor.return_value.execute.side_effect = RuntimeError('private')
            with self.assertRaises(RuntimeError):
                fetch_space_objectives()
        self.assertEqual(conn.close.call_count, 2)

    def render_detail(self, *, closed=False, error=False, payload=None):
        period = date(2026, 11, 30)
        row = {'SubArea_id': 'A1', 'Objective_Desc_BI': ' old purpose '}
        factory = RequestFactory()
        request = factory.post('/', payload) if payload else factory.get('/')
        request.session = {'cms_permissions': {'space_profile_view': True}}
        request.user = MagicMock(username='tester')
        with patch('meters.views.space_profile.get_period_navigation', return_value=(period, [])), \
             patch('meters.views.space_profile.load_space_period', return_value={'rows': [row], 'closed': closed, 'editable': not closed}), \
             patch('meters.views.space_profile.fetch_business_types', return_value=[]), \
             patch('meters.views.space_profile.fetch_space_objectives', return_value=['food'], side_effect=RuntimeError('private') if error else None) as lookup:
            response = space_profile_preview(request, subarea_id='A1')
        return response, lookup

    def test_detail_has_searchable_select_and_preserves_legacy_and_cancel(self):
        response, lookup = self.render_detail()
        lookup.assert_called_once()
        self.assertContains(response, 'data-space-purpose')
        self.assertContains(response, 'space_purpose.js')
        self.assertContains(response, '<option value="food">food</option>', html=True)
        self.assertContains(response, '<option value="old purpose" selected>old purpose (ค่าเดิม)</option>', html=True)
        self.assertContains(response, '<option value="ยกเลิก">ยกเลิก</option>', html=True)

    def test_history_reads_original_without_loading_master(self):
        response, lookup = self.render_detail(closed=True)
        lookup.assert_not_called()
        self.assertContains(response, '<fieldset disabled')
        self.assertContains(response, 'old purpose (ค่าเดิม)')

    def test_master_failure_preserves_value_and_hides_private_error(self):
        response, _ = self.render_detail(error=True)
        self.assertContains(response, 'โหลดตัวเลือกวัตถุประสงค์ไม่สำเร็จ')
        self.assertContains(response, 'old purpose (ค่าเดิม)')
        self.assertNotContains(response, 'private')

    def test_save_keeps_text_value_in_existing_field(self):
        payload = dict(action='save', floor='1', products='food', business_type='retail', shop_name='shop', purpose='food')
        with patch('meters.views.space_profile.save_space_details') as save:
            response, lookup = self.render_detail(payload=payload)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(save.call_args.args[2]['Objective_Desc_BI'], 'food')
        lookup.assert_not_called()

    def test_required_and_length_validation_unchanged(self):
        form = SpaceDetailsForm(dict(floor='1', products='food', business_type='retail', shop_name='shop', purpose='x' * 256))
        self.assertFalse(form.is_valid())
        self.assertIn('purpose', form.errors)
        form = SpaceDetailsForm(dict(floor='1', products='food', business_type='retail', shop_name='shop', purpose=''))
        self.assertFalse(form.is_valid())
        self.assertIn('purpose', form.errors)
