import re
import sys
from extractor import extract_text

REPEAT_LIMIT = 5      # one keyword this many times = suspicious
DUMP_LIMIT = 8        # this many keywords in a single line = keyword dump
DENSITY_LIMIT = 0.15  # keywords making up this share of all words
MIN_WORDS_FOR_DENSITY = 40   # too short a resume says nothing about density


def load_keywords(path):
    with open(path, encoding="utf-8") as f:
        return [line.strip().lower() for line in f if line.strip()]


def count_keywords(text, keywords):
    text = text.lower()
    return {k: len(re.findall(r"\b" + re.escape(k) + r"\b", text))
            for k in keywords}


def analyze(pdf_path, keywords):
    text = extract_text(pdf_path)
    total_words = max(len(text.split()), 1)
    counts = count_keywords(text, keywords)
    flags = []

    for k, c in counts.items():
        if c >= REPEAT_LIMIT:
            flags.append(f"'{k}' repeated {c} times")

    for line in text.splitlines():
        found = [k for k in keywords
                 if re.search(r"\b" + re.escape(k) + r"\b", line.lower())]
        if len(found) >= DUMP_LIMIT:
            flags.append(f"keyword dump line: {line[:60]}")

    density = sum(counts.values()) / total_words
    if total_words >= MIN_WORDS_FOR_DENSITY and density >= DENSITY_LIMIT:
        flags.append(f"keyword density {density:.0%} of all words")

    return flags, density


if __name__ == "__main__":
    kws = load_keywords("Samples/keywords.txt")
    flags, density = analyze(sys.argv[1], kws)
    print(f"Keyword density: {density:.1%}")
    if not flags:
        print("No keyword stuffing detected.")
    else:
        print(f"WARNING: {len(flags)} flag(s)")
        for f in flags:
            print("  -", f)