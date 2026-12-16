"""Step 3: decide APPROVE or MANUAL_REVIEW by fixed rules. No LLM is used here.

APPROVE only if all of these hold, otherwise MANUAL_REVIEW with every reason found:
- every document names the same patient (same name and date of birth, compared here);
- the request details the output needs are found and their quotes are verified;
- the target finding has the same location in the request and in the imaging report, the LLM is certain
  which finding the request is for, and when both documents give a size the sizes are equal (compared here);
- each of the four conditions is answered "yes", with at least one quote, and every quote is verified;
- every deciding measured value is inside the range or threshold written in the documents (compared here):
  all compared values of conditions 1-3, and the safety tests (clotting, platelets, FEV1) of condition 4;
- no evidence comes from a document that names a different patient.
"""

import re
from dataclasses import dataclass
from datetime import datetime

from prior_auth.pdf_reader import Document
from prior_auth.schema import CaseExtraction, Evidence
from prior_auth.verify import find_problem, normalize

APPROVE = "APPROVE"
MANUAL_REVIEW = "MANUAL_REVIEW"

# The usual written forms of a full date. Two-digit years are left out on purpose: they are ambiguous.
DATE_FORMATS = ["%m/%d/%Y", "%m-%d-%Y", "%m.%d.%Y", "%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y",
                "%B %d, %Y", "%b %d, %Y", "%b. %d, %Y", "%d %B %Y", "%d %b %Y", "%B %d %Y"]

# Standard names of blood clotting tests, used to report the coagulation status.
COAGULATION_TESTS = {"pt", "inr", "ptt", "aptt", "platelet", "platelets", "fibrinogen"}
# The pre-procedure tests that decide the safety of a biopsy: clotting and lung reserve. Other values outside
# their range (for example glucose in a diabetic patient) are reported for the reviewer but do not decide.
SAFETY_TESTS = COAGULATION_TESTS | {"fev1"}


def is_safety_test(name: str) -> bool:
    return bool(SAFETY_TESTS & set(re.findall(r"[a-z0-9]+", name.lower())))


@dataclass(frozen=True)
class Decision:
    status: str
    reasons: list[str]  # why the case needs manual review; empty when approved
    notes: list[str]  # values outside their range that do not decide the case, for the reviewer


def format_date(date: str | None) -> str | None:
    """Any of the usual written forms -> 'YYYY-MM-DD'. None if the date is not in a known form."""
    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime((date or "").strip(), date_format).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def possible_dates(date: str | None) -> set[str]:
    """Every date the text can mean. '03/04/1958' can be March 4 or April 3; 'April 3, 1958' only April 3.
    A text that is not a known date form is kept as its digits, so it can still be compared."""
    dates = set()
    for date_format in DATE_FORMATS:
        try:
            dates.add(datetime.strptime((date or "").strip(), date_format).strftime("%Y-%m-%d"))
        except ValueError:
            pass
    return dates or {re.sub(r"\D", "", date or "")}


def agreed_date(dates: list[str]) -> str | None:
    """The one date that all the written dates can mean together, or None if there is no single such date."""
    common = set.intersection(*(possible_dates(d) for d in dates)) if dates else set()
    return next(iter(common)) if len(common) == 1 and "-" in next(iter(common)) else None


def first_number(text: str | None) -> float | None:
    match = re.search(r"\d+(?:\.\d+)?", text or "")
    return float(match.group()) if match else None


def within_reference(value: str | None, reference: str | None) -> bool | None:
    """True or False if the value can be compared with the written range or threshold, None if it cannot."""
    number = first_number(value)
    reference = (reference or "").strip()
    if number is None or not reference:
        return None
    range_match = re.fullmatch(r"[^\d]*(\d+(?:\.\d+)?)\s*(?:-|–|—|to|and)\s*(\d+(?:\.\d+)?).*", reference)
    if range_match:
        low, high = float(range_match.group(1)), float(range_match.group(2))
        return low <= number <= high
    sign, limit = threshold(reference)
    if sign is None:
        return None
    return {">": number > limit, "<": number < limit, ">=": number >= limit, "<=": number <= limit}[sign]


def threshold(reference: str) -> tuple[str | None, float | None]:
    """The comparison sign and limit of a threshold written with a sign ('≥8mm') or in words ('8mm or larger')."""
    text = reference.lower()
    match = re.search(r"(>=|≥|<=|≤|>|<)\s*(\d+(?:\.\d+)?)", text)
    if match:
        return {"≥": ">=", "≤": "<="}.get(match.group(1), match.group(1)), float(match.group(2))
    limit = first_number(text)
    if limit is None:
        return None, None
    word_signs = [
        (r"\bor (more|larger|greater|higher|above)\b|\bat least\b|\band above\b", ">="),
        (r"\bor (less|smaller|lower|below)\b|\bat most\b|\band below\b", "<="),
        (r"\b(more|greater|larger|higher) than\b|\babove\b|\bover\b", ">"),
        (r"\b(less|smaller|lower) than\b|\bbelow\b|\bunder\b", "<"),
    ]
    for pattern, sign in word_signs:
        if re.search(pattern, text):
            return sign, limit
    return None, None


def name_key(name: str) -> tuple[str, str]:
    """'SMITH, JOHN A.' and 'John Smith' -> ('smith', 'john'): last and first name, middle names ignored."""
    if "," in name:
        last, _, rest = name.partition(",")
        first = rest.split()[0] if rest.split() else ""
    else:
        parts = name.split()
        first, last = (parts[0], parts[-1]) if parts else ("", "")
    return normalize(last), normalize(first)


def coagulation_status(extraction: CaseExtraction) -> str:
    """Decided by code, from the clotting tests compared with the ranges printed on their report."""
    results = [
        within_reference(m.value.value, m.reference.value)
        for _, condition in extraction.conditions
        for m in condition.measurements
        if COAGULATION_TESTS & set(re.findall(r"[a-z]+", m.name.lower()))
    ]
    if not results or None in results:
        return "Unknown"
    return "Normal" if all(results) else "Abnormal"


def decide(extraction: CaseExtraction, documents: list[Document]) -> Decision:
    reasons, notes = [], []
    request = extraction.request
    patients = extraction.patient_in_each_document

    # Documents that name a different patient than the request: nothing in them may count as evidence.
    other_patient_documents = {
        p.document for p in patients
        if (p.name.value and name_key(p.name.value) != name_key(request.patient.name.value))
        or (p.date_of_birth.value
            and not possible_dates(p.date_of_birth.value) & possible_dates(request.patient.date_of_birth.value))
    }

    def check(evidence: Evidence, label: str, allow_other_patient: bool = False) -> None:
        problem = find_problem(evidence, documents)
        if problem:
            reasons.append(f"{label}: {problem}")
        elif evidence.document in other_patient_documents and not allow_other_patient:
            reasons.append(f"{label}: the evidence comes from {evidence.document}, which names a different patient")

    for evidence, label in [
        (request.case_id, "case id"),
        (request.patient.name, "patient name"),
        (request.patient.date_of_birth, "patient date of birth"),
        (request.procedure, "requested procedure"),
    ]:
        check(evidence, label)

    # Rule 0: every document names the same patient. Names are compared by last and first name (middle names
    # and initials ignored),
    # dates of birth by every day they can mean (07/22/1955 and July 22, 1955 are the same; 03/04/1958 can be
    # March 4 or April 3), or by their digits if not readable.
    for document in documents:
        if not any(p.document == document.name for p in patients):
            reasons.append(f"same patient: no patient name and date of birth given for {document.name}")
    for p in patients:
        check(p.name, f"same patient, name in {p.document}", allow_other_patient=True)
        check(p.date_of_birth, f"same patient, date of birth in {p.document}", allow_other_patient=True)
    # A document without a name or date of birth is already reported above as missing; compare only the given ones.
    if len({name_key(p.name.value) for p in patients if p.name.value}) > 1:
        reasons.append("same patient: the patient name differs between documents")
    # Two dates agree if they can mean the same day: 03/04/1958 agrees with both 'March 4' and 'April 3, 1958'.
    written = [p.date_of_birth.value for p in patients if p.date_of_birth.value]
    if written and not set.intersection(*(possible_dates(d) for d in written)):
        reasons.append("same patient: the date of birth differs between documents")

    target = extraction.target_finding
    for evidence, label in [
        (target.location_in_request, "target finding location in request"),
        (target.location_in_imaging, "target finding location in imaging"),
    ]:
        check(evidence, label)
    for evidence, label in [
        (target.size_in_request, "target finding size in request"),
        (target.size_in_imaging, "target finding size in imaging"),
    ]:
        if evidence.value:  # a size is optional, but when given it must be verified
            check(evidence, label)
    if target.same_location != "yes":
        reasons.append(f"target finding: location in request and imaging not confirmed as the same ({target.same_location})")
    if target.target_is_certain != "yes":
        reasons.append(f"target finding: not certain which finding the request is for ({target.target_is_certain})")
    # Sizes are compared only when both documents give one; without sizes the location identifies the finding.
    request_size, imaging_size = first_number(target.size_in_request.value), first_number(target.size_in_imaging.value)
    if request_size is not None and imaging_size is not None and request_size != imaging_size:
        reasons.append(f"target finding: size differs between request ({target.size_in_request.value}) and imaging ({target.size_in_imaging.value})")

    for name, condition in extraction.conditions:
        if condition.answer != "yes":
            reasons.append(f"{name}: answered '{condition.answer}'")
        if not condition.evidence:
            reasons.append(f"{name}: no quote given")
        for evidence in condition.evidence:
            check(evidence, name)
        for measurement in condition.measurements:
            label = f"{name}, {measurement.name}"
            # In condition 4 only the safety tests decide; in conditions 1-3 every compared value decides.
            deciding = name != "no_contraindication" or is_safety_test(measurement.name)
            if not deciding:
                inside = within_reference(measurement.value.value, measurement.reference.value)
                if inside is False:
                    notes.append(f"{measurement.name}: {measurement.value.value} is outside {measurement.reference.value}")
                continue
            check(measurement.value, label)
            if not measurement.reference.value:
                # A clotting result without its printed range cannot be judged. Lung function reports often print
                # no threshold; there the physician's statement decides.
                if COAGULATION_TESTS & set(re.findall(r"[a-z]+", measurement.name.lower())):
                    reasons.append(f"{label}: no reference range is printed, so the value cannot be checked")
                continue
            check(measurement.reference, f"{label} range")
            inside = within_reference(measurement.value.value, measurement.reference.value)
            if inside is None:
                reasons.append(f"{label}: cannot compare '{measurement.value.value}' with '{measurement.reference.value}'")
            elif not inside:
                reasons.append(f"{label}: {measurement.value.value} is outside {measurement.reference.value}")

    return Decision(status=MANUAL_REVIEW if reasons else APPROVE, reasons=reasons, notes=notes)
