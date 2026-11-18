"""Candidate profile extraction: contacts, experience, sector, UG/PG marks.

Everything here is rule-based (regular expressions and keyword lists), so a
value that cannot be found is returned as None instead of being guessed.
"""
import datetime
import os
import re
import sys

from extractor import extract_text, ResumeReadError, SUPPORTED

EXPERIENCED_MIN_YEARS = 1.0   # this much work experience or more = experienced
CGPA_TO_PERCENT = 9.5         # common approximation for a 10-point CGPA

# ---------- Contact details ----------
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
GITHUB_RE = re.compile(
    r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9][A-Za-z0-9_-]{0,38})",
    re.I)
LINKEDIN_RE = re.compile(
    r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/in/([A-Za-z0-9_%-]+)", re.I)
PHONE_RE = re.compile(r"(?<![\w/.])(\+?\(?\d[\d\s().-]{8,17}\d)(?![\w/])")
YEAR_LIST_RE = re.compile(r"(?:(?:19|20)\d{2}[\s.-]+){2,}(?:19|20)\d{2}")


def find_phone(text):
    cleaned = EMAIL_RE.sub(" ", text)
    cleaned = re.sub(r"(?:https?://|www\.)\S+", " ", cleaned)
    for match in PHONE_RE.finditer(cleaned):
        candidate = match.group(1).strip()
        digits = re.sub(r"\D", "", candidate)
        if 10 <= len(digits) <= 13 and not YEAR_LIST_RE.fullmatch(candidate):
            return candidate
    return None


NOT_A_NAME = {"resume", "curriculum vitae", "cv", "profile", "summary",
              "objective", "contact", "education", "experience", "skills",
              "projects", "declaration", "personal details"}
TITLE_WORDS = {"engineer", "developer", "manager", "analyst", "designer",
               "intern", "resume", "curriculum", "vitae", "summary",
               "objective", "profile", "experience", "education", "skills",
               "projects", "python", "java"}


def find_name(lines):
    for line in lines[:8]:
        line = line.strip()
        words = line.split()
        if not 2 <= len(words) <= 4:
            continue
        if line.lower() in NOT_A_NAME or re.search(r"[\d@:/|,]", line):
            continue
        if any(w.lower() in TITLE_WORDS for w in words):
            continue
        if all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]*", w) for w in words):
            return line.title() if line.isupper() else line
    return None


# ---------- Sections ----------
EXPERIENCE_HEADERS = {
    "experience", "work experience", "professional experience", "employment",
    "employment history", "work history", "career history",
    "industry experience", "relevant experience"}
INTERNSHIP_HEADERS = {"internship", "internships", "internship experience"}
EDUCATION_HEADERS = {
    "education", "academic background", "academic qualifications",
    "educational qualifications", "qualifications", "academics"}
OTHER_HEADERS = {
    "skills", "technical skills", "key skills", "core competencies",
    "projects", "academic projects", "personal projects", "certifications",
    "achievements", "awards", "summary", "professional summary", "objective",
    "career objective", "profile", "languages", "interests", "hobbies",
    "declaration", "references", "personal details", "personal information",
    "contact", "extracurricular activities", "training", "publications"}


def header_kind(line):
    words = line.split()
    if not words or len(words) > 4:
        return None
    key = re.sub(r"^[^A-Za-z]+|[^A-Za-z]+$", "", line).lower()
    if key in EXPERIENCE_HEADERS:
        return "experience"
    if key in INTERNSHIP_HEADERS:
        return "internship"
    if key in EDUCATION_HEADERS:
        return "education"
    if key in OTHER_HEADERS:
        return "other"
    return None


def split_sections(lines):
    """Return a list of (kind, lines). Lines before the first header are 'top'."""
    sections, kind, buf = [], "top", []
    for line in lines:
        k = header_kind(line.strip())
        if k:
            sections.append((kind, buf))
            kind, buf = k, []
        else:
            buf.append(line)
    sections.append((kind, buf))
    return sections


# ---------- Experience ----------
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
          "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DATE = rf"(?:{_MON}[\s,.'-]*)?(?:19|20)\d{{2}}|\d{{1,2}}/(?:19|20)\d{{2}}"
RANGE_RE = re.compile(
    rf"({_DATE})\s*(?:-|–|—|to|until|till)\s*"
    rf"({_DATE}|present|current|now|till date|ongoing|today)", re.I)
BULLETS = ("•", "-", "*", "·", "▪")
INTERN_RE = re.compile(r"\b(?:intern|interns|internship|trainee|apprentice)\b", re.I)
STATED_RE = re.compile(
    r"(\d{1,2}(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?"
    r"(?:[a-z]+\s+){0,2}experience", re.I)


def to_year_fraction(token):
    token = token.strip().lower()
    today = datetime.date.today()
    if token in {"present", "current", "now", "till date", "ongoing", "today"}:
        return today.year + (today.month - 1) / 12
    m = re.fullmatch(r"(\d{1,2})/((?:19|20)\d{2})", token)
    if m:
        return int(m.group(2)) + (int(m.group(1)) - 1) / 12
    year = int(re.search(r"(?:19|20)\d{2}", token).group(0))
    month = re.match(r"[a-z]{3}", token)
    if month and month.group(0) in MONTHS:
        return year + (MONTHS[month.group(0)] - 1) / 12
    return float(year)


def merge_intervals(intervals):
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def experience_from_dates(sections):
    """Total years of non-internship work in experience sections."""
    intervals = []
    for kind, lines in sections:
        if kind != "experience":
            continue
        for i, line in enumerate(lines):
            for m in RANGE_RE.finditer(line):
                start, end = to_year_fraction(m.group(1)), to_year_fraction(m.group(2))
                if not 0 <= end - start <= 50:
                    continue
                context = [lines[i]]
                if i > 0:
                    context.append(lines[i - 1])
                if i + 1 < len(lines):
                    nxt = lines[i + 1].strip()
                    if len(nxt.split()) <= 8 and not nxt.startswith(BULLETS):
                        context.append(nxt)
                if INTERN_RE.search(" ".join(context)):
                    continue                      # internships are not counted
                intervals.append((start, end))
    return sum(e - s for s, e in merge_intervals(intervals))


def stated_experience(text):
    values = [float(v) for v in STATED_RE.findall(text) if float(v) <= 40]
    return max(values) if values else None


# ---------- Sector ----------
SECTOR_KEYWORDS = {
    "IT / Software": ["software", "developer", "programming", "backend",
                      "frontend", "full stack", "full-stack", "devops", "cloud",
                      "web application", "api", "database", "qa", "testing",
                      "data engineer", "data analyst", "cybersecurity", "it services"],
    "Finance / Banking": ["bank", "banking", "finance", "financial", "accounting",
                          "accounts", "audit", "loan", "insurance", "investment",
                          "fintech", "credit", "taxation"],
    "Healthcare": ["hospital", "clinical", "pharma", "pharmaceutical", "patient",
                   "nursing", "medical", "healthcare", "diagnostic"],
    "Education": ["teacher", "lecturer", "school", "university", "college",
                  "tutor", "curriculum", "professor", "faculty", "teaching"],
    "Manufacturing": ["manufacturing", "plant", "production", "assembly",
                      "mechanical", "quality control", "factory", "fabrication"],
    "Marketing / Sales": ["marketing", "sales", "seo", "campaign", "brand",
                          "social media", "business development", "lead generation"],
    "Retail / E-commerce": ["retail", "store", "e-commerce", "ecommerce",
                            "merchandising", "inventory", "customer service"],
    "Telecom": ["telecom", "telecommunication", "network operations", "5g"],
    "Hospitality": ["hotel", "hospitality", "restaurant", "tourism", "travel"],
    "Logistics": ["logistics", "supply chain", "warehouse", "shipping", "freight"],
}


def without_internships(lines):
    """Drop internship entries so they do not count towards the sector."""
    kept, skipping = [], False
    for line in lines:
        is_bullet = line.strip().startswith(BULLETS)
        if INTERN_RE.search(line) and not is_bullet:
            skipping = True                       # an internship title starts
            continue
        if skipping:
            date_only = not RANGE_RE.sub("", line).strip(" -–—|,()")
            if is_bullet or date_only:
                continue
            skipping = False                      # next entry begins here
        kept.append(line)
    return kept


def find_sectors(sections):
    text = " ".join(" ".join(without_internships(lines))
                    for kind, lines in sections
                    if kind == "experience").lower()
    if not text.strip():
        return []
    scores = {}
    for sector, words in SECTOR_KEYWORDS.items():
        score = sum(len(re.findall(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", text))
                    for w in words)
        if score:
            scores[sector] = score
    ranked = sorted(scores, key=scores.get, reverse=True)
    strong = [s for s in ranked if scores[s] >= 2]
    return (strong or ranked)[:2]


# ---------- Education ----------
SCHOOL_RE = re.compile(
    r"\b(?:10th|12th|sslc|ssc|hsc|puc|higher secondary|senior secondary|"
    r"secondary school|intermediate|pre-university|cbse|icse|state board|"
    r"class\s*(?:10|12|x|xii))\b", re.I)
PG_RE = re.compile(
    r"\b(?:m\.?\s?tech|mca|m\.?\s?sc|m\.?\s?com|mba|pgdm|master(?:'s|s)?|"
    r"post\s?graduate|postgraduate)\b", re.I)
PG_STRICT_RE = re.compile(r"\bM\.?E\b|\bM\.?A\b")
UG_RE = re.compile(
    r"\b(?:b\.?\s?tech|bca|b\.?\s?sc|b\.?\s?com|bba|bachelor(?:'s|s)?|"
    r"undergraduate|b\.?\s?des|b\.?\s?pharm)\b", re.I)
UG_STRICT_RE = re.compile(r"\bB\.?E\b|\bB\.?A\b")


def line_level(line):
    is_pg = bool(PG_RE.search(line) or PG_STRICT_RE.search(line))
    is_ug = bool(UG_RE.search(line) or UG_STRICT_RE.search(line))
    if SCHOOL_RE.search(line) and not (is_pg or is_ug):
        return "school"
    if is_pg and not is_ug:
        return "pg"
    if is_ug:
        return "ug"
    return None


def find_score(text):
    """Return (percentage, original text) or (None, None)."""
    m = re.search(r"(\d{2,3}(?:\.\d+)?)\s*%", text)
    if m and 30 <= float(m.group(1)) <= 100:
        return float(m.group(1)), m.group(0).strip()
    m = re.search(r"\b(c?gpa|cpi|sgpa|dgpa)\s*(?:of|[:=-])?\s*(\d{1,2}(?:\.\d+)?)"
                  r"(?:\s*/\s*(\d{1,2}(?:\.\d+)?))?", text, re.I)
    if m:
        label, value = m.group(1).lower(), float(m.group(2))
        scale = float(m.group(3)) if m.group(3) else (4.0 if label == "gpa" and value <= 4 else 10.0)
        return convert_grade(value, scale), m.group(0).strip()
    m = re.search(r"(\d{1,2}(?:\.\d+)?)\s*/\s*(10|4(?:\.0+)?)\b", text)
    if m:
        return convert_grade(float(m.group(1)), float(m.group(2))), m.group(0).strip()
    m = re.search(r"(\d{1,2}(?:\.\d+)?)\s*(?:cgpa|gpa)\b", text, re.I)
    if m:
        return convert_grade(float(m.group(1)), 10.0), m.group(0).strip()
    m = re.search(r"(?:percentage|aggregate|marks|score)\s*[:=-]?\s*(\d{2,3}(?:\.\d+)?)",
                  text, re.I)
    if m and 30 <= float(m.group(1)) <= 100:
        return float(m.group(1)), m.group(0).strip()
    return None, None


def convert_grade(value, scale):
    if scale == 10:
        return round(value * CGPA_TO_PERCENT, 1) if value <= 10 else None
    return round(value / scale * 100, 1) if value <= scale else None


def find_education(sections, all_lines):
    lines = [l for kind, ls in sections if kind == "education" for l in ls]
    if not lines:
        lines = all_lines
    entries, current = [], None
    for line in lines:
        level = line_level(line)
        if level:
            current = {"level": level, "text": line}
            entries.append(current)
        elif current is not None and len(current["text"].splitlines()) < 4:
            current["text"] += "\n" + line
    result = {"ug": (None, None), "pg": (None, None)}
    for level in ("ug", "pg"):
        for e in entries:
            if e["level"] == level:
                score = find_score(e["text"])
                if score[0] is not None:
                    result[level] = score
                    break
    return result


# ---------- Main entry point ----------
def parse_profile(text):
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    sections = split_sections(lines)
    github = GITHUB_RE.search(text)
    linkedin = LINKEDIN_RE.search(text)
    email = EMAIL_RE.search(text)

    from_dates = experience_from_dates(sections)
    stated = stated_experience(text)
    if from_dates > 0:
        years, source = round(from_dates, 1), "dates"
    elif stated is not None:
        years, source = stated, "stated"
    else:
        years, source = 0.0, "none"

    has_sections = any(kind != "top" for kind, _ in sections)
    if years >= EXPERIENCED_MIN_YEARS:
        level = "experienced"
    elif not has_sections and source == "none":
        level = "unknown"
    else:
        level = "fresher"

    education = find_education(sections, lines)
    return {
        "name": find_name(lines),
        "email": email.group(0) if email else None,
        "phone": find_phone(text),
        "github": f"https://github.com/{github.group(1)}" if github else None,
        "linkedin": f"https://www.linkedin.com/in/{linkedin.group(1)}" if linkedin else None,
        "experience_years": years,
        "experience_source": source,
        "level": level,
        "sectors": find_sectors(sections) if level == "experienced" else [],
        "ug_percent": education["ug"][0], "ug_raw": education["ug"][1],
        "pg_percent": education["pg"][0], "pg_raw": education["pg"][1],
    }


def show(path):
    try:
        profile = parse_profile(extract_text(path))
    except ResumeReadError as e:
        print(f"{os.path.basename(path)}: cannot process ({e})")
        return
    print(f"\n{os.path.basename(path)}")
    for key, value in profile.items():
        print(f"  {key:<18}{value}")


if __name__ == "__main__":
    target = sys.argv[1]
    if os.path.isdir(target):
        for name in sorted(os.listdir(target)):
            if name.lower().endswith(SUPPORTED):
                show(os.path.join(target, name))
    else:
        show(target)