# Prior Authorization AI Reviewer

Reads the documents of a prior-authorization case (any number of PDFs), extracts the
key request and clinical data with an LLM, and returns a recommendation
(`APPROVE` / `MANUAL_REVIEW`) with an explanation. Every extracted value is linked to
the document, page and quote it came from.

**Input:** a folder of text-based PDF files (one case). Other file types in the folder are ignored, and scanned pages without a text layer are not read.

> Work in progress. Run instructions, decision logic and known limitations are added
> as each part is built.

## Setup
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Step 1: read a case folder
```bash
python -m prior_auth.pdf_reader /path/to/case_folder
```
Prints every document found, its page count and the start of its text.
Duplicates (an identical file or identical text) are read once and reported.

## Notes on the sample case
- The PET-CT report itself is not in the case folder. Its result appears only as a quote in the request
  form and the clinical summary. The stronger support for the tissue-sampling recommendation is therefore
  the independent radiologist's report: "tissue sampling recommended".
