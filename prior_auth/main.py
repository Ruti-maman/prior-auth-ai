"""Run the whole review for one case folder and write the result.

    python -m prior_auth.main <case_folder>

Writes two files in output/:
- <case_id>.json           the result, in the structure the assignment asks for;
- <case_id>.evidence.json  every extracted value with its document, page and quote, the decision reasons,
                           and any value whose quote could not be verified.
"""

import json
import re
import sys
from pathlib import Path

from prior_auth.decision import APPROVE, agreed_date, coagulation_status, decide, first_number, format_date
from prior_auth.extractor import extract_case
from prior_auth.pdf_reader import read_case
from prior_auth.verify import find_problem

OUTPUT_FOLDER = Path(__file__).resolve().parent.parent / "output"


def format_name(name: str | None) -> str | None:
    """'JOHNSON, MARGARET A.' -> 'Margaret A. Johnson' (the output shows first names first)."""
    if not name:
        return None
    last, _, first = name.partition(",")
    full = f"{first.strip()} {last.strip()}" if first else name.strip()
    return " ".join(part.capitalize() for part in full.split())


def format_number(text: str | None) -> int | float | None:
    """'SUVmax 4.2' -> 4.2, '62%' -> 62."""
    number = first_number(text)
    return int(number) if number is not None and number.is_integer() else number


def format_lung_rads(text: str | None) -> str | None:
    """'Lung-RADS Category: 4B' -> '4B'. Lung-RADS categories are 0-4, optionally with A, B, X or S."""
    match = re.search(r"\b([0-4][ABXS]?)\b", (text or "").replace("Lung-RADS", ""))
    return match.group(1) if match else None


def date_of_birth(extraction) -> str | None:
    """The date of birth as YYYY-MM-DD. An ambiguous date such as 03/04/1958 is settled by the other documents
    when they write the same date unambiguously; otherwise the US order (month/day) is used, as in Medicare forms."""
    written = [extraction.request.patient.date_of_birth.value]
    written += [p.date_of_birth.value for p in extraction.patient_in_each_document if p.date_of_birth.value]
    return agreed_date([d for d in written if d]) or format_date(extraction.request.patient.date_of_birth.value)


def build_result(extraction, decision) -> dict:
    """The final output, in exactly the structure and formats of the assignment."""
    request, summary, wording = extraction.request, extraction.clinical_summary, extraction.output_wording
    if decision.status == APPROVE:
        reason = wording.reason
    else:
        reason = "Manual review needed: " + "; ".join(decision.reasons)
    return {
        "case_id": request.case_id.value or None,
        "patient": {
            "name": format_name(request.patient.name.value),
            "date_of_birth": date_of_birth(extraction),
            "mrn": request.patient.mrn.value or None,
        },
        "request": {
            "procedure": request.procedure.value or None,
            "cpt_codes": [match.group() for code in request.cpt_codes if (match := re.search(r"\d{5}", code.value or ""))],
            "requested_date": format_date(request.requested_date_of_service.value),
        },
        "clinical_summary": {
            "finding": wording.finding,
            "nodule_size": summary.nodule_size.value or None,
            "lung_rads": format_lung_rads(summary.lung_rads.value),
            "suv_max": format_number(summary.suv_max.value),
            "fev1_percent": format_number(summary.fev1_percent.value),
            "dlco_percent": format_number(summary.dlco_percent.value),
            "coagulation_status": coagulation_status(extraction),
        },
        "recommendation": {"status": decision.status, "reason": reason},
    }


def unverified_values(extraction, documents) -> list[str]:
    """Values shown in the result or the additional details whose quote is not on the named page
    (they do not change the decision)."""
    request = extraction.request
    shown = [("patient mrn", request.patient.mrn), ("requested date", request.requested_date_of_service)]
    shown += [(f"cpt code {code.value}", code) for code in request.cpt_codes]
    shown += [(f"clinical summary {name}", evidence) for name, evidence in extraction.clinical_summary]
    shown += [(detail.note, e) for detail in extraction.additional_details for e in detail.evidence]
    problems = []
    for label, evidence in shown:
        if evidence.value:
            problem = find_problem(evidence, documents)
            if problem:
                problems.append(f"{label}: {problem}")
    return problems


def reviewer_notes(extraction, documents) -> list[dict]:
    """The LLM's notes for the reviewer, each marked with whether all its quotes were found."""
    return [
        {"note": note.note, "quotes_verified": all(find_problem(e, documents) is None for e in note.evidence) and bool(note.evidence)}
        for note in extraction.notes_for_reviewer
    ]


def pages_without_text(documents) -> list[str]:
    """Pages with no text, usually scans: the tool cannot read them, so the reviewer should."""
    return [
        f"{d.name} page {p.number}: no text, probably a scanned page, so the tool could not read it. "
        "Please check it by eye."
        for d in documents
        for p in d.pages
        if not p.text.strip()
    ]


def main(folder: Path) -> None:
    documents, duplicates = read_case(folder)
    extraction, usage = extract_case(documents)
    decision = decide(extraction, documents)
    result = build_result(extraction, decision)
    evidence = {
        "decision_reasons": decision.reasons,
        "out_of_range_not_deciding": decision.notes,
        "notes_for_reviewer": reviewer_notes(extraction, documents),
        "unverified_values": unverified_values(extraction, documents),
        "duplicate_files_skipped": duplicates,
        "pages_without_text": pages_without_text(documents),
        "extraction": extraction.model_dump(),
    }

    OUTPUT_FOLDER.mkdir(exist_ok=True)
    name = re.sub(r"[^\w.-]", "_", result["case_id"] or "case")
    (OUTPUT_FOLDER / f"{name}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (OUTPUT_FOLDER / f"{name}.evidence.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"\nResult saved to output/{name}.json")
    print(f"The sources (document, page and quote) behind every value and the reasons for the decision are in output/{name}.evidence.json")
    print(f"Tokens: {usage.input_tokens} in, {usage.output_tokens} out")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m prior_auth.main <case_folder>")
    main(Path(sys.argv[1]))
