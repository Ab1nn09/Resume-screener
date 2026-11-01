import sys
import pdfplumber


def extract_text(pdf_path):
    """Read a PDF and return all its text as one string."""
    pages_text = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            pages_text.append(text)
    return "\n".join(pages_text).strip()


if __name__ == "__main__":
    path = sys.argv[1]
    text = extract_text(path)
    print(f"Characters extracted: {len(text)}")
    print(f"Words extracted: {len(text.split())}")
    print("--- Preview ---")
    print(text[:500])