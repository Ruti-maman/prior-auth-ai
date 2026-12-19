# Prior Authorization AI Reviewer

An AI tool for the claims team. It reads the documents of a prior-authorization request for a lung biopsy,
checks them against the approval conditions, and recommends **`APPROVE`** or **`MANUAL_REVIEW`**, with the reason.

> **The AI reads and quotes. The code decides.**
> Every value in the result can be traced to a document, a page and an exact quote, and every quote is checked
> against the documents before it is used. When anything is missing, unclear or contradictory, the case goes to a
> person.

## At a glance

| | |
|---|---|
| **Input** | A folder of PDF documents for one case, any number of files |
| **Output** | The result in the required JSON format, and an evidence file with the source of every value |
| **Decision** | `APPROVE` only when every condition is proven by verified quotes; otherwise `MANUAL_REVIEW` with every reason |
| **AI model** | Claude (Anthropic), used only to read and quote |
| **Sample case** | `PA-2025-847291` → `APPROVE`, identical to the expected result field by field |

## How it works

```
 case folder (PDFs)
        │
  1. Read      pdf_reader.py   PDF → text, page by page; duplicate files are read once
        │
  2. Extract   extractor.py    Claude fills a fixed form: values, answers and exact quotes with document and page
        │
  3. Verify    verify.py       every quote must be on the page it names, or it does not count
        │
  4. Decide    decision.py     fixed rules in code: same patient, same nodule, four conditions, test ranges
        │
  5. Output    main.py         output/<case_id>.json  +  output/<case_id>.evidence.json
```

## Result for the sample case

`output/PA-2025-847291.json`:

```json
{
  "case_id": "PA-2025-847291",
  "patient": { "name": "Margaret A. Johnson", "date_of_birth": "1952-03-15", "mrn": "847291" },
  "request": {
    "procedure": "Robotic-Assisted Transbronchial Lung Biopsy",
    "cpt_codes": ["31629", "31632", "77012"],
    "requested_date": "2025-12-10"
  },
  "clinical_summary": {
    "finding": "Suspicious right upper lobe pulmonary nodule",
    "nodule_size": "18 x 15 mm", "lung_rads": "4B", "suv_max": 4.2,
    "fev1_percent": 62, "dlco_percent": 58, "coagulation_status": "Normal"
  },
  "recommendation": { "status": "APPROVE", "reason": "..." }
}
```

All 15 values match the expected result of the assignment. The reason is written from the verified evidence, so
its wording differs from the example while saying the same thing. The evidence file holds 147 quotes, all found
in the documents.

## Setup, step by step

1. Install Python 3.12 or newer from python.org (tick "Add Python to PATH" during installation).
2. Open a terminal in the project folder and create a virtual environment:
   `python -m venv .venv` and then `.venv\Scripts\activate`
3. Install the libraries: `pip install -r requirements.txt`
4. Copy `.env.example` to a new file named `.env`, open it, and paste your Anthropic API key after the equals sign. The `.env` file is ignored by git, so the key is never uploaded.
5. Keep the case PDFs in a folder outside the project, never inside it.
6. Run the tool as described in "How to run" below.

Common problems: if `python` is not recognized, reinstall Python with "Add Python to PATH" ticked. If the tool says the key is missing, check that `.env` sits in the project's main folder.

## How to run

Requires Python (tested with 3.14) and an Anthropic API key.

```bash
python -m venv .venv
.venv\Scripts\activate                 # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                 # macOS / Linux: cp .env.example .env
```

Fill in `.env` (it is never committed):

```
ANTHROPIC_API_KEY=<your key>
ANTHROPIC_MODEL=claude-opus-5-5
```

Run the review on a case folder:

```bash
python -m prior_auth.main <path/to/case_folder>
```

The result is printed and saved to `output/<case_id>.json`. The evidence file `output/<case_id>.evidence.json`
holds the source of every value (document, page and quote), the reasons for the decision and notes for the
reviewer, and lists the pages without text (usually scans), which the tool cannot read. It also keeps request
details that are not part of the result format, each with its quote: the requesting physician, the facility,
the diagnoses (ICD-10) and any stated risk of malignancy (for example the Brock model).
One run costs about $0.30–0.40 and takes a few minutes.

Checks that need no API key:

```bash
python -m unittest discover tests             # 35 tests of the quote check, the decision rules and the output format
python -m prior_auth.pdf_reader <case_folder> # step 1 only: the documents and pages that were read
```

## How the recommendation is made

`APPROVE` only if **all** of these hold. Otherwise `MANUAL_REVIEW`, listing every reason found.

1. **Same patient in every document.** Last and first name (a middle initial is ignored) and date of birth. No
   evidence may come from a document that names a different patient. Dates are compared by every day they can
   mean: "07/22/1955" and "July 22, 1955" agree, and "03/04/1958" agrees with both March 4 and April 3.
2. **Same nodule.** The target in the request and in the imaging report is in the same location (and of the same
   size, when given).
3. **The four conditions of the assignment**, each answered `yes` by Claude with verified quotes:
   1. a suspicious finding that requires further investigation,
   2. a physician's recommendation for tissue sampling,
   3. the procedure matches the findings and the patient's condition,
   4. the pre-procedure tests show no clear contraindication.

   Hedged wording ("cannot be excluded", "indeterminate") does not count as suspicious, and a recommendation
   written only in the request form does not count as a physician's recommendation.
4. **Test values inside their printed ranges.** Claude copies the value and the range; the code compares them.
   The safety tests decide: clotting tests, platelets, and FEV1 when a threshold is printed. Other values out of
   range, such as glucose, are listed for the reviewer. A clotting result without a printed range cannot be
   judged, so it goes to a person.

**Who writes what in the result:** names, dates, numbers and codes are copied from the documents and formatted by
code, and the coagulation status is set by code. Only the short finding phrase and, for `APPROVE`, the reason are
written by Claude from the verified evidence. For `MANUAL_REVIEW` the code writes the reason.

## Why the result can be trusted

- **No invented evidence.** A quote that is not found on its page is rejected.
- **No arithmetic by the AI.** Every comparison of a value with its range is done in code.
- **No guessing.** Claude is told to use only the documents. A missing or unclear point is answered `unclear`,
  which leads to manual review.
- **Doubt goes to a person.** The tool never rejects a request; it only approves a case that is fully proven.
- **The documents are never changed.** The tool only reads them.
- **Everything can be checked.** The evidence file shows where each value came from.

## Testing

- **Unit tests** (`tests/`): fake quotes, wrong pages, values out of range, a different patient in one document,
  the wrong nodule, and more. Each must lead to the expected result.
- **21 practice cases** with fictional patients, run through the whole tool. Each hides one or more traps, and
  the expected result was written down before running. Examples: clotting tests out of range, no recommendation
  for tissue sampling, two nodules in one lobe, a lab report of another patient with the same name, a scanned
  page, a duplicate document, a left/right contradiction, a physician-stated contraindication, an addendum that
  downgrades the finding, values exactly on the edge of their range, and a long case with many irrelevant
  abnormal values.
- **What the failures taught.** Ranges and thresholds are written in many ways, and the first version understood
  only some of them. Now the code also reads a range written with a word ("0.9 to 1.1", not only "0.9-1.1") and
  a threshold written in words ("8mm or larger", "at least 60%", not only "≥8mm"). Other fixes: dates in
  different forms, a missing middle initial, abnormal values that do not concern biopsy safety, and evidence taken
  from another patient's document. With the current code, all 21 practice cases and the sample case give the
  expected result (re-checked on their saved model answers), and no quote was ever invented.

## Notes on the sample case

The tool lists these for the reviewer; they do not change the decision:
- The PET-CT report is referred to but is not in the case; its result appears only in the request form and the
  clinical summary.
- The age is 72 in the request form and 73 in the pulmonary function report.
- How the nodule was found differs between documents (chest X-ray in the request form, screening CT elsewhere).
- CPT 31632 is for an additional lobe, although one lobe is targeted, and CPT 77012 is for needle placement
  guidance, although a transbronchial approach is planned.
- The EKG and the anesthesia evaluation were not yet done at the time of the consultation.

## Known limitations

- Scanned pages (images without text) are not read, and checkboxes cannot be told apart.
- The quote check catches invented evidence, not a misunderstanding of a genuine quote. The explanations and
  quotes are kept so a person can check them.
- An ambiguous date such as 03/04/1958 is settled by another document that writes it unambiguously; if none
  does, the US order (month/day) is used, as in Medicare forms. A two-digit year is not guessed.
- The finding phrase and the reason are written by Claude, so their wording can vary between runs.
- The rules are written for biopsy requests. Other procedures would need their own rules.
- Real patient data must be sent only under a paid or enterprise agreement with the AI provider.

## Next steps

- **Connect to the claims system.** Pick a member from the members table by name or ID, fetch the documents of
  their open request, run the review and write the result back to their file. A whole queue of requests could
  then be reviewed in one run.
- **Open a Jira ticket for manual review**, with the reasons and the quotes, so the reviewer starts from the
  points that need checking instead of from the first page.
- **A reviewer screen for non-programmers:** the recommendation at the top, and next to each condition the quote,
  highlighted on the original PDF page, with one click.
- **Ask for what is missing.** When a document is missing (as the PET-CT report here), draft a request to the
  provider listing exactly what is needed.
- **Learn from the reviewers.** Record the reviewer's final decision next to the tool's recommendation, to measure
  accuracy and find which rules need tuning.
- **Coverage rules from the insurer's policy** kept in a separate file, so they can change without changing code.
- **Read scanned pages and checkboxes** by also sending page images to the model, while keeping the text check
  where text exists.
- **Keep the practice cases as a regression set** and run it on every change.

## Project structure

```
prior_auth/
  pdf_reader.py            1. reads the PDFs and skips duplicates
  extractor.py             2. sends the documents and the instructions to Claude
  llm_client.py               the connection to the Claude API
  review_instructions.md      the rules Claude follows
  schema.py                   the fixed form Claude must fill
  verify.py                3. checks every quote against the documents
  decision.py              4. the approval rules
  main.py                  5. runs everything and writes the result
tests/                     unit tests
output/                    the result and the evidence file for the sample case
```
