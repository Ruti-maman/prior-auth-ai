# Prior Authorization AI Reviewer

Reads the documents of a prior-authorization case (any number of PDFs), extracts the
key request and clinical data with an LLM, and returns a recommendation
(`APPROVE` / `MANUAL_REVIEW`) with an explanation. Every extracted value is linked to
the document, page and quote it came from.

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
