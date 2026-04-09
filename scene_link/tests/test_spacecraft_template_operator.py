"""Unit tests for spacecraft template operator input helpers.

Run with:
    python -m unittest space1_unity_export.tests.test_spacecraft_template_operator
"""

import unittest

from .. import template_input


class TestTemplateInput(unittest.TestCase):
    def test_sanitize_ship_name_valid(self):
        value, error = template_input.sanitize_ship_name("Example Utility Shuttle")
        self.assertEqual(value, "Example_Utility_Shuttle")
        self.assertEqual(error, "")

    def test_sanitize_ship_name_invalid_chars(self):
        value, error = template_input.sanitize_ship_name("Bad/Ship")
        self.assertEqual(value, "")
        self.assertIn("invalid characters", error)

    def test_sanitize_ship_name_required(self):
        value, error = template_input.sanitize_ship_name("   ")
        self.assertEqual(value, "")
        self.assertIn("required", error)

    def test_clamp_deck_count_high(self):
        value, changed = template_input.clamp_deck_count(25)
        self.assertEqual(value, 10)
        self.assertTrue(changed)

    def test_clamp_deck_count_in_range(self):
        value, changed = template_input.clamp_deck_count(4)
        self.assertEqual(value, 4)
        self.assertFalse(changed)

    def test_parse_deck_names_fills_missing(self):
        names = template_input.parse_deck_names("Bridge, Hab", 3)
        self.assertEqual(names, ["Bridge", "Hab", "Deck03"])

    def test_parse_deck_names_normalizes_symbols(self):
        names = template_input.parse_deck_names("Bridge!, Engineering Bay", 2)
        self.assertEqual(names, ["Bridge", "Engineering_Bay"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
