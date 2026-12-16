"""Step 1: turn every PDF in a case folder into plain text, page by page.

Nothing here is specific to one case: the folder may hold any number of PDFs
with any names. Page numbers are kept so later steps can cite their sources.
"""

import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium


@dataclass(frozen=True)
class Page:
    number: int  # 1-based, as a person would count pages
    text: str


@dataclass(frozen=True)
class Document:
    name: str  # file name, used as the source in citations
    pages: list[Page]

    def text_with_page_markers(self) -> str:
        """Prepare the document for the LLM: all pages joined into one text.
        Each page starts with a marker like "[file.pdf | page 2]",
        so the LLM can tell us exactly where it found each value.
        """
        return "\n".join(f"[{self.name} | page {p.number}]\n{p.text}" for p in self.pages)


def read_pdf(path: Path) -> Document:
    """Turn one PDF file into a Document: its text, page by page, with page numbers.
    Pages are kept separate so the code can flag empty pages and, later,
    check each quote from the LLM against the page it cites.
    PDFium (the PDF engine of Chrome) decodes every font by its own encoding, as the PDF standard
    defines it, so symbols such as "≥" come out right.
    """
    pdf = pdfium.PdfDocument(path)
    try:
        pages = [
            Page(number=i + 1, text=pdf[i].get_textpage().get_text_range().replace("\r\n", "\n"))
            for i in range(len(pdf))
        ]
    finally:
        pdf.close()
    return Document(name=path.name, pages=pages)


def fingerprint(data: bytes) -> str:
    """Short ID computed from the content: same content, same ID."""
    return hashlib.sha256(data).hexdigest()


def read_case(folder: Path) -> tuple[list[Document], list[str]]:
    """Read all PDFs in the folder, sorted by file name for a stable order.

    A document is skipped as a duplicate if it is the same file as one already read,
    or has the same text (e.g. the same document saved again by another program).
    Documents without text (scans) are compared by file only, since all of them have
    the same empty text.
    """
    pdf_paths = sorted(folder.glob("*.pdf"))
    if not pdf_paths:
        raise FileNotFoundError(f"No PDF files found in {folder}")
    documents, duplicates = [], []
    seen_files, seen_texts = {}, {}
    for path in pdf_paths:
        file_id = fingerprint(path.read_bytes())
        if file_id in seen_files:
            duplicates.append(f"{path.name} is the same file as {seen_files[file_id]}")
            continue
        document = read_pdf(path)
        text = " ".join(" ".join(p.text for p in document.pages).split())  # ignore spacing differences
        text_id = fingerprint(text.encode())
        if text and text_id in seen_texts:
            duplicates.append(f"{path.name} has the same text as {seen_texts[text_id]}")
            continue
        seen_files[file_id] = path.name
        if text:
            seen_texts[text_id] = path.name
        documents.append(document)
    return documents, duplicates


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m prior_auth.pdf_reader <case_folder>")
    documents, duplicates = read_case(Path(sys.argv[1]))
    for doc in documents:
        empty_pages = [p.number for p in doc.pages if not p.text.strip()]
        print(f"=== {doc.name}: {len(doc.pages)} pages, empty pages: {empty_pages or 'none'}")
        print(doc.pages[0].text[:300], "\n")
    for note in duplicates:
        print(f"!!! Duplicate skipped: {note}")
