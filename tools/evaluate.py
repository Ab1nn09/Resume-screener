"""Scores ShortlistIQ against the labelled test set in Dataset/.
Run from the main project folder:  python tools/evaluate.py
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scipy.stats import spearmanr

from filters import apply_filters
from screener import screen_files

FOLDER = "Dataset"
JOB = ("We are hiring a Python and Java developer with SQL, AWS, Docker and Git experience. "
       "Kubernetes, React, machine learning and agile working are a plus.")
KEYWORDS = ["python", "java", "sql", "aws", "docker", "git", "kubernetes", "react",
            "machine learning", "agile"]

manifest = {m["file"]: m for m in json.load(open(os.path.join(FOLDER, "manifest.json")))}
files = [(f, os.path.join(FOLDER, f)) for f in sorted(manifest)]
t0 = time.time()
report = screen_files(JOB, KEYWORDS, files)
elapsed = time.time() - t0

group = {}
for g in ("results", "duplicates", "flagged", "unreadable"):
    for item in report[g]:
        group[item["file"]] = (g, item)

def pct(a, b): return f"{100 * a / b:.1f}%" if b else "n/a"
def line(title): print("\n" + title + "\n" + "-" * len(title))

print(f"ShortlistIQ evaluation on {len(manifest)} labelled resumes "
      f"({elapsed:.1f} s in total, {1000 * elapsed / len(manifest):.0f} ms per resume)")
kinds = {}
for m in manifest.values(): kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
print("Test set:", ", ".join(f"{v} {k}" for k, v in kinds.items()))
print("Unreadable files:", [f for f, (g, _) in group.items() if g == "unreadable"] or "none")

# ---------------- 1. Integrity check ----------------
line("1. Integrity check (hidden text and keyword stuffing)")
tp = fp = fn = tn = 0; fps, fns = [], []
for f, m in manifest.items():
    predicted = group[f][0] == "flagged"
    if m["expected_flag"] and predicted: tp += 1
    elif m["expected_flag"]: fn += 1; fns.append(f"{f} ({m['manipulation']})")
    elif predicted: fp += 1; fps.append(f"{f} ({m['manipulation'] or m['kind']}): {group[f][1]['flags'][0][:60]}")
    else: tn += 1
print(f"  True positives {tp} | False negatives {fn} | False positives {fp} | True negatives {tn}")
prec = tp / (tp + fp) if tp + fp else 0; rec = tp / (tp + fn) if tp + fn else 0
print(f"  Precision {prec:.1%} | Recall {rec:.1%} | F1 {2*prec*rec/(prec+rec) if prec+rec else 0:.1%} | "
      f"Accuracy {(tp+tn)/len(manifest):.1%}")
print("  Missed (false negatives):", fns or "none")
print("  Wrongly flagged (false positives):", fps or "none")
by_type = {}
for f, m in manifest.items():
    if m["kind"] == "manipulated":
        t = m["manipulation"] + "/" + m["format"]; by_type.setdefault(t, [0, 0])
        by_type[t][1] += 1; by_type[t][0] += group[f][0] == "flagged"
print("  Detected by technique:", ", ".join(f"{t} {a}/{b}" for t, (a, b) in sorted(by_type.items())))

# ---------------- 2. Duplicates ----------------
line("2. Duplicate detection")
exp = {f: m for f, m in manifest.items() if m["kind"] == "duplicate"}
pred = {f: g[1] for f, g in group.items() if g[0] == "duplicates"}
pairs = {frozenset((f, m["dup_of"])) for f, m in exp.items()}
found_pairs = {frozenset((f, d["duplicate_of"])) for f, d in pred.items()}
hit = pairs & found_pairs
print(f"  Copy pairs in the set: {len(pairs)} | found: {len(hit)} | pairs reported that are not real: {len(found_pairs - pairs)}")
print(f"  Recall {pct(len(hit), len(pairs))} | Precision {pct(len(hit), len(found_pairs))}")
for f, m in exp.items():
    pair = frozenset((f, m["dup_of"]))
    print(f"    {f:<24} {m['dup_kind']:<38} -> {'found' if pair in found_pairs else 'NOT found'}")
for pair in found_pairs - pairs: print("    false pair:", sorted(pair))

# ---------------- 3. Parser ----------------
line("3. Resume parsing (honest and duplicate resumes)")
fields = {k: [0, 0] for k in ("name", "email", "phone", "github", "linkedin", "level", "years", "sector", "ug %", "pg %")}
by_layout = {}; year_errors = []; misses = []
def count(k, ok, f=None, note=""):
    fields[k][1] += 1; fields[k][0] += bool(ok)
    if not ok and f: misses.append(f"{f}: {k} {note}")
for f, m in manifest.items():
    if m["kind"] not in ("honest", "duplicate") or group[f][0] == "unreadable": continue
    if m.get("dup_kind", "").startswith("same email"): continue   # its text was replaced on purpose
    p = group[f][1]["profile"]
    count("name", p["name"] == m["name"], f, f"got {p['name']!r} expected {m['name']!r}")
    count("email", p["email"] == m["email"], f, f"got {p['email']!r}")
    got_phone = "".join(c for c in (p["phone"] or "") if c.isdigit())[-10:]
    count("phone", got_phone == m["phone_digits"], f, f"got {p['phone']!r} expected digits {m['phone_digits']}")
    count("github", p["github"] == m["github"], f, f"got {p['github']!r}")
    count("linkedin", p["linkedin"] == m["linkedin"], f, f"got {p['linkedin']!r}")
    true_level = m.get("true_level", m["level"])
    ok_level = p["level"] == true_level
    count("level", ok_level, f, f"got {p['level']} expected {true_level}")
    lay = by_layout.setdefault(m["layout"], [0, 0]); lay[1] += 1; lay[0] += ok_level
    if true_level == "experienced" and m["layout"] != "F":
        tol = 1.0 * max(m["jobs"], 1) if m["year_only"] else 0.25
        err = abs(p["experience_years"] - m["years"]); year_errors.append((err, m["year_only"]))
        count("years", err <= tol, f, f"got {p['experience_years']} expected {m['years']} (tolerance {tol})")
        if m["sectors"]: count("sector", m["sectors"][0] in p["sectors"], f, f"got {p['sectors']} expected {m['sectors']}")
    if true_level == "fresher": count("years", p["experience_years"] < 1, f, f"fresher got {p['experience_years']} yrs")
    count("ug %", (m["ug"] is None and p["ug_percent"] is None) or (m["ug"] is not None and p["ug_percent"] is not None and abs(p["ug_percent"] - m["ug"]) <= 0.6), f, f"got {p['ug_percent']} expected {m['ug']}")
    count("pg %", (m["pg"] is None and p["pg_percent"] is None) or (m["pg"] is not None and p["pg_percent"] is not None and abs(p["pg_percent"] - m["pg"]) <= 0.6), f, f"got {p['pg_percent']} expected {m['pg']}")
for k, (a, b) in fields.items():
    print(f"  {k:<9} {a:>3}/{b:<3} {pct(a, b)}")
month = [e for e, y in year_errors if not y]; yr = [e for e, y in year_errors if y]
if month: print(f"  Experience error (month-level dates): mean {sum(month)/len(month):.2f} years, max {max(month):.2f}")
if yr: print(f"  Experience error (year-only dates):   mean {sum(yr)/len(yr):.2f} years, max {max(yr):.2f}")
print("  Level accuracy by resume layout:", ", ".join(f"{k}: {a}/{b}" for k, (a, b) in sorted(by_layout.items())))
print("  Parsing misses:")
for x in misses[:25]: print("    -", x)
if len(misses) > 25: print(f"    ... and {len(misses) - 25} more")

# ---------------- 4. Ranking ----------------
line("4. Ranking")
ranked = report["results"]
truth_cov = [len(set(manifest[r["file"]]["skills_listed"]) & set(KEYWORDS)) / len(KEYWORDS) for r in ranked]
scores = [r["score"] for r in ranked]
rho, _ = spearmanr(scores, truth_cov)
print(f"  Ranked resumes: {len(ranked)} | agreement with true skill coverage (Spearman rho): {rho:.2f}")
top5 = ranked[:5]
print("  Top 5:", ", ".join(f"{r['file']} {r['score']:.0%}" for r in top5))
bad = [r["file"] for r in ranked if r["file"] in manifest and manifest[r["file"]]["expected_flag"]]
print("  Manipulated resumes that slipped into the ranking:", bad or "none")

# ---------------- 5. Filters ----------------
line("5. Filter ordering (Experienced filter)")
order = apply_filters(report["results"], {"level": "experienced", "sectors": [], "active": True})
labels = [manifest[r["file"]].get("true_level", manifest[r["file"]]["level"]) for r in order]
seen_fresher = False; violations = 0
for lab in labels:
    if lab == "fresher": seen_fresher = True
    elif lab == "experienced" and seen_fresher: violations += 1
print(f"  Experienced candidates ranked below a fresher: {violations} of {labels.count('experienced')}")
first_fresh = labels.index("fresher") if "fresher" in labels else len(labels)
print(f"  Experienced block: {first_fresh} candidates, then {len(labels) - first_fresh} others")
json.dump({"tp": tp, "fp": fp, "fn": fn, "tn": tn}, open(os.path.join(FOLDER, "evaluation_results.json"), "w"))