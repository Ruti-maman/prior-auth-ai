# Prior Authorization AI Reviewer

Reviews a prior-authorization request for a tissue biopsy. It reads the case documents (any number of PDFs),
uses an LLM to find the written evidence for each approval condition, checks every piece of evidence in code,
and returns a recommendation, `APPROVE` or `MANUAL_REVIEW`, with its reason.

**Input:** a folder of text-based PDF files (one case). Other file types in the folder are ignored, and scanned
pages without a text layer are not read. The tool only reads the documents; it never changes them.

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

The result is printed and saved to `output/<case_id>.json`. The sources behind every value (document, page and
quote), the decision reasons and the notes for the reviewer are saved to `output/<case_id>.evidence.json`.
It also keeps request details that are not part of the result format, each with its quote: the requesting
physician, the facility, the diagnoses (ICD-10) and any stated risk of malignancy (for example the Brock model).
One run on the sample case costs about $0.30–0.40 and takes a few minutes.

Checks that need no API key:

```bash
python -m unittest discover tests            # 35 tests of the quote check, the decision rules and the output format
python -m prior_auth.pdf_reader <case_folder> # step 1 only: the documents and pages that were read
```

## Output for the sample case

`output/PA-2025-847291.json` holds the full result. Its structure and values match the expected result of the
assignment field by field, with `"status": "APPROVE"`. The reason is written from the verified evidence, so its
wording differs from the example while saying the same thing.

## How the recommendation is made

The LLM reads and quotes; the code decides.

1. **Read** (`pdf_reader.py`). Every PDF in the folder becomes text, page by page, with PDFium (the PDF engine of
   Chrome), which decodes each font by the PDF standard. Duplicate files, or files with the same text, are read once.
2. **Extract** (`extractor.py`, `llm_client.py`). The text is sent to Claude with the rules in
   `review_instructions.md`. Claude must return a fixed form (`schema.py`): for each condition an answer
   (`yes`, `unclear` or `no`), an explanation and exact quotes with document and page. It must not use outside
   knowledge or guess.
3. **Verify** (`verify.py`). Every quote must appear on the page it names, and every value inside that page.
   A quote that is not found does not count.
4. **Decide** (`decision.py`). `APPROVE` only if all of these hold, otherwise `MANUAL_REVIEW` with every reason found:
   - all documents name the same patient (last and first name, middle initials ignored, and the date of birth),
     and no evidence comes from a document that names a different patient. Dates of birth are compared by every
     day they can mean: "07/22/1955" and "July 22, 1955" agree, and an ambiguous "03/04/1958" agrees with both
     "March 4, 1958" and "April 3, 1958";
   - the target finding is the same in the request and in the imaging report (location, and size when given);
   - each of the four conditions of the assignment is answered `yes`, with verified quotes:
     1. a suspicious finding that requires further investigation,
     2. a physician's recommendation for tissue sampling,
     3. the procedure matches the findings and the patient's condition,
     4. the pre-procedure tests show no clear contraindication;
   - every deciding measured value is inside the range or threshold printed in the documents; the code makes this
     comparison, not the LLM. In condition 4 only the safety tests decide (clotting tests, platelets, FEV1); other
     values outside their range, such as glucose, are listed for the reviewer. A clotting result printed without
     a range cannot be judged and leads to manual review. Ranges and thresholds are read in the usual written
     forms ("0.9-1.1", "0.9 to 1.1", ">60%", "8mm or larger"). FEV1 is not required: when the report states a
     threshold, a value that does not meet it stops the case; without a threshold, the physician's statement decides.
5. **Output** (`main.py`). Values are copied from the documents and formatted by code (names, dates, numbers,
   codes). The coagulation status is set by code from the clotting tests. Only the short finding phrase and,
   for `APPROVE`, the reason are written by the LLM from the verified evidence. For `MANUAL_REVIEW` the code
   writes the reason.

## Testing

- **Unit tests** (`tests/`): fake quotes, wrong pages, values out of range, a different patient in one document,
  the wrong nodule, and more. Each must lead to the expected result.
- **Practice cases**: 21 made-up cases with fictional patients, run through the whole tool. Each was written to
  test one or more traps, and the expected result was written down before running. Examples: clotting tests or
  platelets out of range, no recommendation for tissue sampling, two nodules in one lobe, a lab report of another
  patient with the same name, a scanned page, a duplicate document, a left/right contradiction, hedged wording
  ("cannot be excluded"), a physician-stated contraindication, a different procedure recommended, an addendum that
  downgrades the finding, growth between two CT reports, values exactly on the edge of their range, a missing
  middle initial, and a long case with many irrelevant abnormal values.
  The failures found the gaps that are now fixed in code: thresholds written in words, ranges written with "to",
  dates written in different forms, a missing middle initial, values that do not concern procedure safety, and
  evidence taken from another patient's document. With the current code all 21 cases and the sample case give the
  expected result when re-checked on their saved model answers. In every run, every quote returned by the model
  was checked against the documents; none was invented.
- On the sample case, the first run returned `MANUAL_REVIEW` because the checks caught a value the LLM had
  paraphrased instead of copying, and a "≥" sign garbled by the PDF reader. Both were fixed (stricter
  instructions, and the PDFium reader). A later run was cut off at the output limit, and the limit was raised.

## Notes on the sample case

The tool lists these for the reviewer; they do not change the decision:
- The PET-CT report is referred to but is not in the case; its result appears only in the request form and the
  clinical summary. The independent radiologist's "tissue sampling recommended" is therefore the stronger support.
- The age is 72 in the request form and 73 in the pulmonary function report.
- How the nodule was found differs between documents (chest X-ray in the request form, screening CT elsewhere).
- CPT 31632 is for an additional lobe, although one lobe is targeted, and CPT 77012 is for needle placement
  guidance, although a transbronchial approach is planned.
- The EKG and the anesthesia evaluation were not yet done at the time of the consultation.

## Known limitations

- Scanned pages (images without text) are not read, and checkboxes cannot be told apart (all are drawn as the
  same square).
- The quote check catches invented evidence, not a misunderstanding of a genuine quote. The explanations and
  quotes are kept so a person can check them.
- An ambiguous date such as 03/04/1958 is settled by the other documents when one of them writes the date
  unambiguously; if none does, the output uses the US order (month/day), as in Medicare forms. Dates with a
  two-digit year are not guessed.
- The finding phrase and the reason are written by the LLM, so their wording can vary between runs.
- The practice cases were written by the same author as the rules, so they mostly test the risks the author
  thought of. A test set written by someone else would be a stronger test.
- The age stated in a document is not checked against the date of birth, and old imaging is not flagged by a
  rule; the model lists such points as notes for the reviewer.
- The rules are written for biopsy requests. Other procedures would need their own rules.
- The free tiers of some LLM providers may use the content sent to them; real patient data needs a paid or
  enterprise agreement.

## What could be improved with more time

- Read scanned pages and checkboxes by also sending page images to the model, while keeping the text check
  where text exists.
- Check consistency between documents in code (ages, dates, codes against the planned procedure).
- Keep the practice cases as a test set with their expected results, and run it on every change.
- Coverage rules from the insurer's policy, kept in a separate file so they can change without changing code.
- A simple interface for reviewers who are not programmers.
