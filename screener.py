import logging
import os
import re
import sys

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from extractor import extract_text, ResumeReadError, SUPPORTED
from detector import find_hidden_text
from keyword_check import load_keywords, analyze
from profile_parser import parse_profile
from duplicates import find_duplicates

logging.getLogger("pdfminer").setLevel(logging.ERROR)  # hide FontBBox warnings


def rank_resumes(job_text, resume_texts):
    """Return a similarity score (0 to 1) between the job and each resume."""
    docs = [job_text] + resume_texts
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    matrix = vectorizer.fit_transform(docs)
    return cosine_similarity(matrix[0:1], matrix[1:])[0]


SKILLS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "skills.txt")


def load_skills():
    try:
        with open(SKILLS_FILE, encoding="utf-8") as f:
            return [line.strip().lower() for line in f if line.strip()]
    except FileNotFoundError:
        return []


def auto_keywords(job_text, resume_texts, n=15):
    """Fallback when no keywords are typed: find known skills mentioned
    in the job description. If none match, use TF-IDF top words."""
    text = job_text.lower()
    found = [s for s in load_skills()
             if re.search(r"(?<![a-z0-9])" + re.escape(s) + r"(?![a-z0-9])", text)]
    if found:
        return found[:n]

    vec = TfidfVectorizer(stop_words="english")
    matrix = vec.fit_transform([job_text] + resume_texts)
    terms = vec.get_feature_names_out()
    row = matrix[0].toarray()[0]
    ranked = sorted(range(len(terms)), key=lambda i: row[i], reverse=True)
    return [terms[i] for i in ranked if row[i] > 0 and len(terms[i]) > 2][:n]


def skill_coverage(text, keywords):
    low = text.lower()
    matched = [k for k in keywords
               if re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", low)]
    missing = [k for k in keywords if k not in matched]
    return matched, missing


def screen_files(job_text, keywords, files):
    """files is a list of (display_name, path). Returns a report dict.

    Every resume ends up in exactly one list:
      unreadable - could not be read
      flagged    - hidden text or keyword stuffing found (not ranked)
      duplicates - a later copy of another resume (not ranked)
      results    - everything else, ranked against the job description
    Only the resumes in `results` are used when match scores are calculated.
    """
    readable, unreadable = [], []
    for name, path in files:
        try:
            readable.append((name, path, extract_text(path)))
        except ResumeReadError as e:
            unreadable.append({"file": name, "error": str(e)})

    auto = False
    if not keywords:
        keywords = auto_keywords(job_text, [t for _, _, t in readable])
        auto = True

    flagged, clean = [], []
    for name, path, text in readable:
        hidden = find_hidden_text(path)
        kw_flags, density = analyze(path, keywords)
        flags = [f'hidden text ({h["reason"]}): "{h["text"][:70]}"'
                 for h in hidden] + kw_flags
        entry = {"file": name, "text": text, "flags": flags,
                 "density": density, "profile": parse_profile(text)}
        (flagged if flags else clean).append(entry)

    dup_map = find_duplicates([e["text"] for e in clean],
                              [e["profile"] for e in clean])
    duplicates = [{"file": clean[i]["file"], "duplicate_of": clean[o]["file"],
                   "similarity": sim, "reason": reason,
                   "profile": clean[i]["profile"], "text": clean[i]["text"]}
                  for i, (o, sim, reason) in sorted(dup_map.items())]
    ranked = [e for i, e in enumerate(clean) if i not in dup_map]

    if ranked:
        sims = rank_resumes(job_text, [e["text"] for e in ranked])
        max_sim = max(sims) or 1          # similarity is relative to this set
        for e, sim in zip(ranked, sims):
            matched, missing = skill_coverage(e["text"], keywords)
            coverage = len(matched) / len(keywords) if keywords else 0
            e.update(score=float(0.7 * coverage + 0.3 * (sim / max_sim)),
                     coverage=coverage, similarity=float(sim),
                     matched=matched, missing=missing)
        ranked.sort(key=lambda e: (-e["score"], -e["similarity"], e["file"]))

    flagged = [{k: e[k] for k in ("file", "flags", "profile", "text")}
               for e in flagged]
    return {"results": ranked, "duplicates": duplicates, "flagged": flagged,
            "unreadable": unreadable, "keywords": keywords,
            "auto_keywords": auto}


def screen(folder, job_path, keywords_path):
    """Command-line version: screen every PDF/DOCX in a folder."""
    with open(job_path, encoding="utf-8") as f:
        job_text = f.read()
    names = sorted(f for f in os.listdir(folder)
                   if f.lower().endswith(SUPPORTED))
    files = [(n, os.path.join(folder, n)) for n in names]
    return screen_files(job_text, load_keywords(keywords_path), files)


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "Samples"
    report = screen(folder, "Samples/job_description.txt",
                    "Samples/keywords.txt")
    print(f"{'Rank':<5}{'Resume':<28}{'Match':<8}")
    print("-" * 45)
    for i, r in enumerate(report["results"], start=1):
        print(f"{i:<5}{r['file']:<28}{r['score']:.0%}")
    if report["duplicates"]:
        print("\nDuplicate copies (not ranked):")
        for d in report["duplicates"]:
            print(f"  {d['file']}: copy of {d['duplicate_of']} "
                  f"({d['similarity']:.0%}, {d['reason']})")
    if report["flagged"]:
        print("\nFlagged for review (not ranked):")
        for f in report["flagged"]:
            print(f"  {f['file']}")
            for flag in f["flags"]:
                print(f"      - {flag}")
    for u in report["unreadable"]:
        print(f"\nSkipped {u['file']}: {u['error']}")