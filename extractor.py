import os
import sys

import pdfplumber
from docx import Document

SUPPORTED = (".pdf", ".docx")


class ResumeReadError(Exception):
    """Raised when a resume can't be read. The message is user-friendly."""


def _extract_pdf(path):
    pages_text = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            pages_text.append(page.extract_text() or "")
    return "\n".join(pages_text).strip()


def _extract_docx(path):
    doc = Document(path)
    lines = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                lines.append(cell.text)
    return "\n".join(lines).strip()


def extract_text(path):
    """Read a PDF or DOCX and return its text, or raise ResumeReadError."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED:
        raise ResumeReadError(
            f"Unsupported file type '{ext}'. Please upload a PDF or DOCX file.")
    try:
        text = _extract_pdf(path) if ext == ".pdf" else _extract_docx(path)
    except FileNotFoundError:
        raise
    except Exception:
        raise ResumeReadError(
            "Could not open this file. It may be corrupted or password-protected.")
    if not text:
        raise ResumeReadError(
            "No readable text found. This may be a scanned document or an image.")
    return text


if __name__ == "__main__":
    try:
        text = extract_text(sys.argv[1])
    except ResumeReadError as e:
        print(f"Cannot process file: {e}")
        sys.exit(1)
    print(f"Characters extracted: {len(text)}")
    print(f"Words extracted: {len(text.split())}")
    print("--- Preview ---")
    print(text[:500])