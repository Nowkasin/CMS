from datetime import date
from unittest.mock import MagicMock

from django.test import SimpleTestCase

from meters.services.space_profile import DETAIL_FIELDS, _live_rows


class SpaceDetailsCarryForwardTests(SimpleTestCase):
    def cursor(self, input_rows, previous_rows):
        cursor = MagicMock()
        results = iter([
            (['SubArea_id'], [('A1',), ('A2',), ('NEW',)]),
            (['SubArea_id', *DETAIL_FIELDS, 'Updated_at'], input_rows),
            (['SubArea_id', *DETAIL_FIELDS], previous_rows),
        ])

        def execute(*args):
            fields, rows = next(results)
            cursor.description = [(field,) for field in fields]
            cursor.fetchall.return_value = rows
        cursor.execute.side_effect = execute
        return cursor

    def test_previous_cancelled_values_are_shown_when_no_input_exists(self):
        cursor = self.cursor([], [('A1', '1', 'ยกเลิก', 'ยกเลิก', 'ยกเลิก', 'ยกเลิก')])
        rows = _live_rows(cursor, date(2026, 11, 30))
        self.assertEqual(rows[0]['Shop_Sell_BI'], 'ยกเลิก')
        self.assertTrue(all(rows[0][field] == 'ยกเลิก' for field in DETAIL_FIELDS[1:]))
        self.assertEqual(rows[2]['Shop_name_BI'], '')
        self.assertEqual(cursor.execute.call_args.args[1:], (date(2026, 11, 30),))

    def test_current_input_overrides_previous_cancelled_values(self):
        cursor = self.cursor(
            [('A1', '2', 'กาแฟ', 'อาหาร', 'Cafe', 'ขายอาหาร', None)],
            [('A1', '1', 'ยกเลิก', 'ยกเลิก', 'ยกเลิก', 'ยกเลิก')],
        )
        rows = _live_rows(cursor, date(2026, 11, 30))
        self.assertEqual(rows[0]['Shop_name_BI'], 'Cafe')
        self.assertEqual(rows[0]['Floor_BI'], '2')
