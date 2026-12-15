"""Step 1: turn every PDF in a case folder into plain text, page by page.

Nothing here is specific to one case: the folder may hold any number of PDFs
with any names. Page numbers are kept so later steps can cite their sources.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

import pdfplumber


@dataclass(frozen=True)
class Page:
    number: int  # 1-based, as a person would count pages
    text: str


@dataclass(frozen=True)
class Document:
    name: str  # file name, used as the source in citations
    pages: list[Page]

    def text_with_page_markers(self) -> str:
        """Full text with a marker before each page, so the LLM can tell us the page."""
        return "\n".join(f"[{self.name} | page {p.number}]\n{p.text}" for p in self.pages)


def read_pdf(path: Path) -> Document:
    with pdfplumber.open(path) as pdf:
        pages = [Page(number=i, text=page.extract_text() or "") for i, page in enumerate(pdf.pages, start=1)]
    return Document(name=path.name, pages=pages)


def read_case(folder: Path) -> list[Document]:
    """Read all PDFs in the folder, sorted by file name for a stable order."""
    pdf_paths = sorted(folder.glob("*.pdf"))
    if not pdf_paths:
        raise FileNotFoundError(f"No PDF files found in {folder}")
    return [read_pdf(path) for path in pdf_paths]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m prior_auth.pdf_reader <case_folder>")
    for doc in read_case(Path(sys.argv[1])):
        empty_pages = [p.number for p in doc.pages if not p.text.strip()]
        print(f"=== {doc.name}: {len(doc.pages)} pages, empty pages: {empty_pages or 'none'}")
        print(doc.pages[0].text[:300], "\n")
