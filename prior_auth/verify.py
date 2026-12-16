"""Check that every quote the LLM returned really appears in the documents.

A quote counts only if it is found on the page the LLM named, in the document it named.
The comparison ignores spaces, line breaks, punctuation and letter case, because PDF text
extraction can split or glue words (for example "Provider: David" comes out as "ProviderD:avid").
"""

import re

from prior_auth.pdf_reader import Document
from prior_auth.schema import Evidence


def normalize(text: str) -> str:
    """Keep only letters and digits, in lower case, so layout differences do not matter."""
    return re.sub(r"[\W_]+", "", text).lower()


def find_problem(evidence: Evidence, documents: list[Document]) -> str | None:
    """Return why this evidence cannot be trusted, or None if its quote and value are on the named page."""
    if not evidence.quote or not evidence.value:
        return "no quote or no value"
    document = next((d for d in documents if d.name == evidence.document), None)
    if document is None:
        return f"document '{evidence.document}' is not in the case"
    page = next((p for p in document.pages if p.number == evidence.page), None)
    if page is None:
        return f"{document.name} has no page {evidence.page}"
    page_text = normalize(page.text)
    # The LLM may shorten a long quote with "..."; every part must still be on the page.
    parts = [normalize(part) for part in re.split(r"\.\.\.|…", evidence.quote)]
    if not all(part in page_text for part in parts if part):
        return f"quote not found on {document.name} page {page.number}"
    if normalize(evidence.value) not in page_text:
        return f"value '{evidence.value}' not found on {document.name} page {page.number}"
    return None
