import logging
import os
import sys

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from extractor import extract_text
from detector import find_hidden_text
from keyword_check import load_keywords, analyze

logging.getLogger("pdfminer").setLevel(logging.ERROR)  # hide FontBBox warnings


def rank_resumes(job_text, resume_texts):
    """Return a similarity score (0 to 1) between the job and each resume."""
    docs = [job_text] + resume_texts
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    matrix = vectorizer.fit_transform(docs)
    return cosine_similarity(matrix[0:1], matrix[1:])[0]


def screen(folder, job_path, keywords_path):
    with open(job_path, encoding="utf-8") as f:
        job_text = f.read()
    keywords = load_keywords(keywords_path)

    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".pdf"))
    paths = [os.path.join(folder, f) for f in files]
    texts = [extract_text(p) for p in paths]
    scores = rank_resumes(job_text, texts)

    results = []
    for name, path, score in zip(files, paths, scores):
        hidden = find_hidden_text(path)
        kw_flags, density = analyze(path, keywords)
        flags = [f"hidden text ({h['reason']})" for h in hidden] + kw_flags
        results.append({"file": name, "score": score,
                        "density": density, "flags": flags})

    results.sort(key=lambda r: r["score"], reverse=True)
    return results


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "Samples"
    results = screen(folder, "Samples/job_description.txt",
                     "Samples/keywords.txt")
    print(f"{'Rank':<5}{'Resume':<28}{'Match':<8}Status")
    print("-" * 70)
    for i, r in enumerate(results, start=1):
        status = "REVIEW" if r["flags"] else "OK"
        print(f"{i:<5}{r['file']:<28}{r['score']:.0%}".ljust(41) + status)
        for flag in r["flags"]:
            print(f"        - {flag}")