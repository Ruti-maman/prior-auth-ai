"""Tests for how values are formatted in the final output."""

import unittest

from prior_auth.main import format_lung_rads, format_name, format_number


class FormatTest(unittest.TestCase):
    def test_lung_rads_keeps_only_the_category(self):
        for written in ["4B", "Lung-RADS 4B", "Lung-RADS Category: 4B"]:
            self.assertEqual(format_lung_rads(written), "4B", written)
        self.assertEqual(format_lung_rads("Lung-RADS Category: 2"), "2")
        self.assertEqual(format_lung_rads("Category 4X"), "4X")
        self.assertIsNone(format_lung_rads(""))

    def test_name_and_numbers(self):
        self.assertEqual(format_name("JOHNSON, MARGARET A."), "Margaret A. Johnson")
        self.assertEqual(format_number("SUVmax 4.2"), 4.2)
        self.assertEqual(format_number("62%"), 62)


if __name__ == "__main__":
    unittest.main()
