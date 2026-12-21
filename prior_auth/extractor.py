"""Step 2: send the case documents to the LLM and get back the filled-in form.

It knows WHAT to send: the instructions in review_instructions.md and the text of every
document, with a marker before each page so the LLM can say where each value came from.
"""

import sys
from pathlib import Path

from prior_auth.llm_client import ask_structured
from prior_auth.pdf_reader import Document, read_case
from prior_auth.schema import CaseExtraction

INSTRUCTIONS_FILE = Path(__file__).with_name("review_instructions.md")


def build_content(documents: list[Document]) -> str:
    """All documents as one text, each page starting with its [file | page N] marker."""
    return "\n\n".join(document.text_with_page_markers() for document in documents)


def extract_case(documents: list[Document]):
    """Return the filled-in form for the case, and the token usage of the request."""
    instructions = INSTRUCTIONS_FILE.read_text(encoding="utf-8")
    # CaseExtraction (from schema.py) is the fixed form Claude must fill in.
    return ask_structured(instructions, build_content(documents), CaseExtraction)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m prior_auth.extractor <case_folder>")
    documents, _ = read_case(Path(sys.argv[1]))
    # Send to Claude: get back the filled-in form and the token usage (this call costs money).
    extraction, usage = extract_case(documents)
    print(extraction.model_dump_json(indent=2))
    print(f"\ninput tokens: {usage.input_tokens}, output tokens: {usage.output_tokens}", file=sys.stderr)
