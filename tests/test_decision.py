"""Tests for the decision rules, on a small made-up case (never real patient files).

Each test starts from a case that must be approved and breaks exactly one thing.
Run: python -m unittest discover tests
"""

import calendar
import unittest

from prior_auth.decision import APPROVE, MANUAL_REVIEW, agreed_date, coagulation_status, decide, format_date, name_key, possible_dates, within_reference
from prior_auth.pdf_reader import Document, Page
from prior_auth.schema import CaseExtraction

DOCUMENTS = [
    Document(name="request.pdf", pages=[Page(number=1, text=(
        "Tracking #: CASE-1\nName: TEST, ANNA DOB: 01/01/1950\nProcedure: Lung Biopsy\n"
        "20mm nodule in the right upper lobe. Not reachable by standard bronchoscopy, so the robotic approach is used."
    ))]),
    Document(name="ct.pdf", pages=[Page(number=1, text=(
        "Patient: TEST, ANNA DOB: 01/01/1950\n"
        "A 20 x 14 mm nodule in the right upper lobe. Highly suspicious for malignancy.\n"
        "A 3mm nodule in the left lower lobe, likely benign.\nTissue sampling recommended."
    ))]),
    Document(name="lab.pdf", pages=[Page(number=1, text=(
        "Patient: TEST, ANNA DOB: 01/01/1950\nINR 1.0 0.9-1.1\nPatient is suitable for invasive procedures."
    ))]),
]


def ev(value, document, quote):
    return {"value": value, "document": document, "page": 1, "quote": quote}


def condition(answer, evidence, measurements=()):
    return {"answer": answer, "explanation": "test", "evidence": list(evidence), "measurements": list(measurements)}


def approved_case() -> dict:
    nothing = {"value": "", "document": "", "page": 0, "quote": ""}
    return {
        "request": {
            "case_id": ev("CASE-1", "request.pdf", "Tracking #: CASE-1"),
            "patient": {"name": ev("TEST, ANNA", "request.pdf", "Name: TEST, ANNA"),
                        "date_of_birth": ev("01/01/1950", "request.pdf", "DOB: 01/01/1950"),
                        "mrn": nothing},
            "procedure": ev("Lung Biopsy", "request.pdf", "Procedure: Lung Biopsy"),
            "cpt_codes": [], "requested_date_of_service": nothing,
        },
        "patient_in_each_document": [
            {"document": d, "name": ev("TEST, ANNA", d, "TEST, ANNA"), "date_of_birth": ev("01/01/1950", d, "DOB: 01/01/1950")}
            for d in ["request.pdf", "ct.pdf", "lab.pdf"]
        ],
        "target_finding": {
            "location_in_request": ev("right upper lobe", "request.pdf", "20mm nodule in the right upper lobe"),
            "location_in_imaging": ev("right upper lobe", "ct.pdf", "nodule in the right upper lobe"),
            "size_in_request": ev("20mm", "request.pdf", "20mm nodule in the right upper lobe"),
            "size_in_imaging": ev("20 x 14 mm", "ct.pdf", "A 20 x 14 mm nodule"),
            "same_location": "yes",
            "target_is_certain": "yes",
            "target_reason": "Only the right upper lobe nodule matches the request.",
        },
        "other_findings": [ev("3mm", "ct.pdf", "A 3mm nodule in the left lower lobe, likely benign.")],
        "clinical_summary": {k: nothing for k in ["finding", "nodule_size", "lung_rads", "suv_max",
                                                  "fev1_percent", "dlco_percent", "coagulation_status"]},
        "output_wording": {"finding": "Suspicious right upper lobe nodule",
                           "reason": "The documents support tissue sampling."},
        "notes_for_reviewer": [],
        "additional_details": [],
        "conditions": {
            "suspicious_finding": condition("yes", [ev("Highly suspicious", "ct.pdf", "Highly suspicious for malignancy.")]),
            "tissue_sampling_recommended": condition("yes", [ev("Tissue sampling recommended", "ct.pdf", "Tissue sampling recommended.")]),
            "procedure_matches": condition("yes", [ev("robotic", "request.pdf", "Not reachable by standard bronchoscopy, so the robotic approach is used.")]),
            "no_contraindication": condition(
                "yes",
                [ev("suitable", "lab.pdf", "Patient is suitable for invasive procedures.")],
                [{"name": "INR", "value": ev("1.0", "lab.pdf", "INR 1.0"), "reference": ev("0.9-1.1", "lab.pdf", "INR 1.0 0.9-1.1")}],
            ),
        },
    }


def run(case: dict):
    return decide(CaseExtraction.model_validate(case), DOCUMENTS)


class DecideTest(unittest.TestCase):
    def test_complete_case_is_approved(self):
        decision = run(approved_case())
        self.assertEqual(decision.status, APPROVE, decision.reasons)

    def test_condition_not_yes_needs_review(self):
        case = approved_case()
        case["conditions"]["tissue_sampling_recommended"]["answer"] = "unclear"
        self.assertEqual(run(case).status, MANUAL_REVIEW)

    def test_made_up_quote_needs_review(self):
        case = approved_case()
        case["conditions"]["suspicious_finding"]["evidence"] = [ev("benign", "ct.pdf", "The nodule is benign.")]
        self.assertEqual(run(case).status, MANUAL_REVIEW)

    def test_condition_without_quote_needs_review(self):
        case = approved_case()
        case["conditions"]["procedure_matches"]["evidence"] = []
        self.assertEqual(run(case).status, MANUAL_REVIEW)

    def test_value_outside_range_needs_review(self):
        documents = DOCUMENTS[:2] + [Document(name="lab.pdf", pages=[Page(number=1, text="Patient: TEST, ANNA DOB: 01/01/1950\nINR 1.5 0.9-1.1\nPatient is suitable for invasive procedures.")])]
        case = approved_case()
        case["conditions"]["no_contraindication"]["measurements"][0]["value"] = ev("1.5", "lab.pdf", "INR 1.5")
        case["conditions"]["no_contraindication"]["measurements"][0]["reference"] = ev("0.9-1.1", "lab.pdf", "INR 1.5 0.9-1.1")
        decision = decide(CaseExtraction.model_validate(case), documents)
        self.assertEqual(decision.status, MANUAL_REVIEW)

    def test_wrong_target_finding_size_needs_review(self):
        case = approved_case()
        case["target_finding"]["size_in_imaging"] = ev("3mm", "ct.pdf", "A 3mm nodule in the left lower lobe")
        self.assertEqual(run(case).status, MANUAL_REVIEW)

    def test_location_not_confirmed_needs_review(self):
        case = approved_case()
        case["target_finding"]["same_location"] = "unclear"
        self.assertEqual(run(case).status, MANUAL_REVIEW)

    def test_no_sizes_but_same_location_is_approved(self):
        case = approved_case()
        no_value = {"value": "", "document": "", "page": 0, "quote": ""}
        case["target_finding"]["size_in_request"] = no_value
        case["target_finding"]["size_in_imaging"] = no_value
        decision = run(case)
        self.assertEqual(decision.status, APPROVE, decision.reasons)

    def test_target_not_certain_needs_review(self):
        case = approved_case()
        case["target_finding"]["target_is_certain"] = "unclear"
        self.assertEqual(run(case).status, MANUAL_REVIEW)

    def test_different_date_of_birth_needs_review(self):
        documents = DOCUMENTS[:2] + [Document(name="lab.pdf", pages=[Page(number=1, text="Patient: TEST, ANNA DOB: 02/02/1960\nINR 1.0 0.9-1.1\nPatient is suitable for invasive procedures.")])]
        case = approved_case()
        case["patient_in_each_document"][2]["date_of_birth"] = ev("02/02/1960", "lab.pdf", "DOB: 02/02/1960")
        decision = decide(CaseExtraction.model_validate(case), documents)
        self.assertEqual(decision.status, MANUAL_REVIEW)

    def test_same_date_of_birth_in_another_format_is_approved(self):
        documents = DOCUMENTS[:2] + [Document(name="lab.pdf", pages=[Page(number=1, text="Patient: TEST, ANNA DOB: January 1, 1950\nINR 1.0 0.9-1.1\nPatient is suitable for invasive procedures.")])]
        case = approved_case()
        case["patient_in_each_document"][2]["date_of_birth"] = ev("January 1, 1950", "lab.pdf", "DOB: January 1, 1950")
        decision = decide(CaseExtraction.model_validate(case), documents)
        self.assertEqual(decision.status, APPROVE, decision.reasons)

    def test_missing_patient_details_are_not_reported_as_different(self):
        case = approved_case()
        case["patient_in_each_document"][2]["name"] = ev("", "", "")
        case["patient_in_each_document"][2]["name"]["page"] = 0
        reasons = run(case).reasons
        self.assertEqual(run(case).status, MANUAL_REVIEW)
        self.assertFalse(any("differs" in r for r in reasons), reasons)

    def test_value_not_relevant_to_safety_does_not_decide(self):
        documents = DOCUMENTS[:2] + [Document(name="lab.pdf", pages=[Page(number=1, text="Patient: TEST, ANNA DOB: 01/01/1950\nINR 1.0 0.9-1.1\nGlucose 184 70-100\nPatient is suitable for invasive procedures.")])]
        case = approved_case()
        case["conditions"]["no_contraindication"]["measurements"].append(
            {"name": "Glucose", "value": ev("184", "lab.pdf", "Glucose 184"), "reference": ev("70-100", "lab.pdf", "Glucose 184 70-100")})
        decision = decide(CaseExtraction.model_validate(case), documents)
        self.assertEqual(decision.status, APPROVE, decision.reasons)
        self.assertTrue(any("Glucose" in note for note in decision.notes))

    def test_safety_value_without_range_needs_review(self):
        case = approved_case()
        case["conditions"]["no_contraindication"]["measurements"][0]["reference"] = {"value": "", "document": "", "page": 0, "quote": ""}
        self.assertEqual(run(case).status, MANUAL_REVIEW)

    def test_evidence_from_another_patients_document_needs_review(self):
        documents = DOCUMENTS + [Document(name="other_ct.pdf", pages=[Page(number=1, text="Patient: TESTER, ANNA DOB: 05/05/1970\nHighly suspicious for malignancy.")])]
        case = approved_case()
        case["patient_in_each_document"].append(
            {"document": "other_ct.pdf", "name": ev("TESTER, ANNA", "other_ct.pdf", "TESTER, ANNA"), "date_of_birth": ev("05/05/1970", "other_ct.pdf", "DOB: 05/05/1970")})
        case["conditions"]["suspicious_finding"]["evidence"] = [ev("Highly suspicious", "other_ct.pdf", "Highly suspicious for malignancy.")]
        reasons = decide(CaseExtraction.model_validate(case), documents).reasons
        self.assertTrue(any("names a different patient" in r for r in reasons), reasons)

    def test_document_without_patient_details_needs_review(self):
        case = approved_case()
        case["patient_in_each_document"] = case["patient_in_each_document"][:2]
        self.assertEqual(run(case).status, MANUAL_REVIEW)


class AmbiguousDateTest(unittest.TestCase):
    def test_ambiguous_date_has_both_meanings(self):
        self.assertEqual(possible_dates("03/04/1958"), {"1958-03-04", "1958-04-03"})
        self.assertEqual(possible_dates("07/22/1955"), {"1955-07-22"})

    def test_other_documents_settle_an_ambiguous_date(self):
        self.assertEqual(agreed_date(["03/04/1958", "April 3, 1958"]), "1958-04-03")
        self.assertEqual(agreed_date(["03/04/1958", "March 4, 1958"]), "1958-03-04")
        self.assertIsNone(agreed_date(["03/04/1958", "03/04/1958"]))  # still two possible days
        self.assertIsNone(agreed_date(["03/04/1958", "05/06/1958"]))  # no common day

    def test_ambiguous_date_agreeing_with_a_clear_date_is_the_same_patient(self):
        documents = DOCUMENTS[:2] + [Document(name="lab.pdf", pages=[Page(number=1, text="Patient: TEST, ANNA DOB: 1 January 1950\nINR 1.0 0.9-1.1\nPatient is suitable for invasive procedures.")])]
        case = approved_case()
        case["patient_in_each_document"][2]["date_of_birth"] = ev("1 January 1950", "lab.pdf", "DOB: 1 January 1950")
        decision = decide(CaseExtraction.model_validate(case), documents)
        self.assertEqual(decision.status, APPROVE, decision.reasons)


class NameKeyTest(unittest.TestCase):
    def test_middle_initial_and_order_do_not_matter(self):
        self.assertEqual(name_key("SMITH, JOHN A."), name_key("SMITH, JOHN"))
        self.assertEqual(name_key("SMITH, JOHN A."), name_key("John A. Smith"))

    def test_different_first_or_last_name_is_different(self):
        self.assertNotEqual(name_key("SMITH, JOHN"), name_key("SMITH, JANE"))
        self.assertNotEqual(name_key("SMITH, JOHN"), name_key("SMYTH, JOHN"))


class CoagulationStatusTest(unittest.TestCase):
    def test_status_is_decided_from_the_clotting_values(self):
        self.assertEqual(coagulation_status(CaseExtraction.model_validate(approved_case())), "Normal")
        case = approved_case()
        case["conditions"]["no_contraindication"]["measurements"][0]["value"] = ev("1.5", "lab.pdf", "INR 1.5")
        self.assertEqual(coagulation_status(CaseExtraction.model_validate(case)), "Abnormal")
        case["conditions"]["no_contraindication"]["measurements"] = []
        self.assertEqual(coagulation_status(CaseExtraction.model_validate(case)), "Unknown")


class WithinReferenceTest(unittest.TestCase):
    def test_ranges_and_thresholds(self):
        self.assertTrue(within_reference("1.0", "0.9-1.1"))
        self.assertFalse(within_reference("1.5", "0.9-1.1"))
        self.assertTrue(within_reference("62%", ">60%"))
        self.assertFalse(within_reference("55%", ">60%"))
        self.assertTrue(within_reference("12mm", "≥8mm"))
        self.assertTrue(within_reference("approximately 12mm", "solid component ≥8mm"))
        self.assertTrue(within_reference("13mm", "8mm or larger"))
        self.assertFalse(within_reference("6mm", "at least 8mm"))
        self.assertTrue(within_reference("62%", "more than 60%"))
        self.assertFalse(within_reference("1.6", "below 1.2"))
        self.assertTrue(within_reference("1.0", "0.9 to 1.1"))
        self.assertFalse(within_reference("1.5", "Reference: 0.9 to 1.1"))
        self.assertTrue(within_reference("1.0", "between 0.9 and 1.1"))
        self.assertTrue(within_reference("1.0", "(0.9 – 1.1)"))


class FormatDateTest(unittest.TestCase):
    def test_common_forms_give_the_same_date(self):
        for written in ["07/22/1955", "07-22-1955", "July 22, 1955", "Jul 22, 1955", "22 July 1955", "1955-07-22", "22/07/1955"]:
            self.assertEqual(format_date(written), "1955-07-22", written)
        self.assertIsNone(format_date("07/22/55"))  # two-digit year: ambiguous, so not guessed

    def test_every_month_by_number_and_by_name(self):
        for month in range(1, 13):
            name, short = calendar.month_name[month], calendar.month_abbr[month]
            expected = f"1960-{month:02d}-15"
            for written in [f"{month:02d}/15/1960", f"{name} 15, 1960", f"{short} 15, 1960", f"15 {name} 1960"]:
                self.assertEqual(format_date(written), expected, written)
        self.assertIsNone(within_reference("12mm", "see report"))


if __name__ == "__main__":
    unittest.main()
