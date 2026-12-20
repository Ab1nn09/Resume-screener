import os
import sys

import pdfplumber
from docx import Document

WHITE_THRESHOLD = 0.88   # colours at or above this count as white (near-white too)
MIN_FONT_SIZE = 3        # text smaller than this is unreadable


# ---------- PDF ----------
def is_white(color):
    """Check if a PDF color value is white (or nearly white)."""
    if color is None:
        return False
    if isinstance(color, (int, float)):
        color = (color,)
    try:
        values = [float(v) for v in color]
    except (TypeError, ValueError):
        return False
    if len(values) in (1, 3):            # grayscale or RGB
        return all(v >= WHITE_THRESHOLD for v in values)
    if len(values) == 4:                 # CMYK: white means no ink
        return all(v <= 1 - WHITE_THRESHOLD for v in values)
    return False


def luminance(color):
    """Brightness of a PDF colour from 0 (black) to 1 (white), or None."""
    if color is None:
        return None
    if isinstance(color, (int, float)):
        color = (color,)
    try:
        v = [float(x) for x in color]
    except (TypeError, ValueError):
        return None
    if len(v) == 1:
        return v[0]
    if len(v) == 3:
        return 0.299 * v[0] + 0.587 * v[1] + 0.114 * v[2]
    if len(v) == 4:
        c, m, y, k = v
        return (0.299 * (1 - c) + 0.587 * (1 - m) + 0.114 * (1 - y)) * (1 - k)
    return None


def dark_rectangles(page):
    """Filled dark boxes on the page, such as a coloured header banner."""
    boxes = []
    for rect in page.rects:
        lum = luminance(rect.get("non_stroking_color"))
        if rect.get("fill") and lum is not None and lum < 0.5:
            boxes.append((rect["x0"], rect["x1"], rect["top"], rect["bottom"]))
    return boxes


def on_dark_background(char, boxes):
    cx = (char["x0"] + char["x1"]) / 2
    cy = (char["top"] + char["bottom"]) / 2
    return any(x0 <= cx <= x1 and top <= cy <= bottom
               for x0, x1, top, bottom in boxes)


def get_reason(char, page, boxes=()):
    """Return why a character is hidden, or None if it looks normal."""
    if is_white(char.get("non_stroking_color")):
        if on_dark_background(char, boxes):
            return None               # light text on a dark banner is visible
        return "white text"
    if char.get("size", 12) < MIN_FONT_SIZE:
        return "tiny font"
    if (char["x1"] < 0 or char["x0"] > page.width
            or char["bottom"] < 0 or char["top"] > page.height):
        return "outside page"
    return None


def find_hidden_text_pdf(pdf_path):
    findings = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            current_reason, current_text = None, ""
            boxes = dark_rectangles(page)
            for char in page.chars:
                reason = get_reason(char, page, boxes)
                if reason == current_reason and reason is not None:
                    current_text += char["text"]
                else:
                    if current_reason and current_text.strip():
                        findings.append({"page": page_num,
                                         "reason": current_reason,
                                         "text": current_text.strip()})
                    current_reason = reason
                    current_text = char["text"] if reason else ""
            if current_reason and current_text.strip():
                findings.append({"page": page_num,
                                 "reason": current_reason,
                                 "text": current_text.strip()})
    return findings


# ---------- DOCX ----------
def get_run_reason(run):
    """Return why a Word text run is hidden, or None if it looks normal."""
    font = run.font
    if font.hidden:
        return "hidden text property"
    rgb = font.color.rgb
    if rgb is not None and all(c >= WHITE_THRESHOLD * 255 for c in rgb):
        return "white text"
    if font.size is not None and font.size.pt < MIN_FONT_SIZE:
        return "tiny font"
    return None


def find_hidden_text_docx(docx_path):
    doc = Document(docx_path)
    paragraphs = list(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                paragraphs.extend(cell.paragraphs)

    findings = []
    for para in paragraphs:
        for run in para.runs:
            reason = get_run_reason(run)
            if reason and run.text.strip():
                findings.append({"page": None,
                                 "reason": reason,
                                 "text": run.text.strip()})
    return findings


# ---------- Entry point used by the screener ----------
def find_hidden_text(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return find_hidden_text_pdf(path)
    if ext == ".docx":
        return find_hidden_text_docx(path)
    return []


if __name__ == "__main__":
    results = find_hidden_text(sys.argv[1])
    if not results:
        print("No hidden text found.")
    else:
        print(f"WARNING: {len(results)} suspicious snippet(s) found")
        for r in results:
            where = f"Page {r['page']}" if r["page"] else "Word file"
            print(f"  {where} | {r['reason']} | {r['text'][:80]}")