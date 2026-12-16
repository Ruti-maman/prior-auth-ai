"""Tests for the quote check. They use small made-up documents, never real patient files.

Run: python -m unittest discover tests
"""

import unittest

from prior_auth.pdf_reader import Document, Page
from prior_auth.schema import Evidence
from prior_auth.verify import find_problem

DOCUMENTS = [
    Document(
        name="report.pdf",
        pages=[
            Page(number=1, text="Patient: TEST, ANNA\nProviderD:avid Test, MD"),
            Page(number=2, text="IMPRESSION:\nThis finding is highly\nsuspicious for malignancy.\nINR 1.0 0.9-1.1"),
        ],
    )
]


def evidence(value, page, quote, document="report.pdf"):
    return Evidence(value=value, document=document, page=page, quote=quote)


class FindProblemTest(unittest.TestCase):
    def test_real_quote_on_named_page_passes(self):
        self.assertIsNone(find_problem(evidence("highly suspicious", 2, "This finding is highly suspicious for malignancy."), DOCUMENTS))

    def test_glued_extraction_text_still_passes(self):
        self.assertIsNone(find_problem(evidence("David Test", 1, "Provider: David Test, MD"), DOCUMENTS))

    def test_shortened_quote_passes(self):
        self.assertIsNone(find_problem(evidence("1.0", 2, "IMPRESSION: ... INR 1.0"), DOCUMENTS))

    def test_made_up_quote_is_caught(self):
        self.assertIsNotNone(find_problem(evidence("benign", 2, "This finding is benign."), DOCUMENTS))

    def test_wrong_page_is_caught(self):
        self.assertIsNotNone(find_problem(evidence("highly suspicious", 1, "This finding is highly suspicious for malignancy."), DOCUMENTS))

    def test_made_up_value_is_caught(self):
        self.assertIsNotNone(find_problem(evidence("2.5", 2, "INR 1.0"), DOCUMENTS))

    def test_unknown_document_is_caught(self):
        self.assertIsNotNone(find_problem(evidence("x", 1, "x", document="missing.pdf"), DOCUMENTS))

    def test_missing_quote_is_caught(self):
        self.assertIsNotNone(find_problem(evidence("1.0", 2, ""), DOCUMENTS))


if __name__ == "__main__":
    unittest.main()
