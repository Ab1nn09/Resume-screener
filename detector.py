import sys
import pdfplumber

WHITE_THRESHOLD = 0.95   # colors at or above this count as "white"
MIN_FONT_SIZE = 3        # text smaller than this is unreadable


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


def get_reason(char, page):
    """Return why a character is hidden, or None if it looks normal."""
    if is_white(char.get("non_stroking_color")):
        return "white text"
    if char.get("size", 12) < MIN_FONT_SIZE:
        return "tiny font"
    if (char["x1"] < 0 or char["x0"] > page.width
            or char["bottom"] < 0 or char["top"] > page.height):
        return "outside page"
    return None


def find_hidden_text(pdf_path):
    """Scan a PDF and return a list of hidden-text findings."""
    findings = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            current_reason, current_text = None, ""
            for char in page.chars:
                reason = get_reason(char, page)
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


if __name__ == "__main__":
    results = find_hidden_text(sys.argv[1])
    if not results:
        print("No hidden text found.")
    else:
        print(f"WARNING: {len(results)} suspicious snippet(s) found")
        for r in results:
            print(f"  Page {r['page']} | {r['reason']} | {r['text'][:80]}")