"""Builds a labelled test set of about 60 fake resumes in Dataset/.

Every resume comes with its true answers (name, contacts, experience, sector,
marks, whether it is manipulated, whether it is a copy) saved in
Dataset/manifest.json. tools/evaluate.py then scores ShortlistIQ against them.
Run from the main project folder:  python tools/make_dataset.py
"""
import datetime
import json
import os
import random
import shutil
import textwrap

from docx import Document
from docx.shared import Pt, RGBColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

random.seed(42)
OUT = "Dataset"
TODAY = datetime.date.today()

FIRST = ["Aarav", "Vihaan", "Ananya", "Diya", "Rohan", "Priya", "Karthik", "Meera", "Arjun", "Sneha",
         "Nikhil", "Isha", "Rahul", "Pooja", "Vikram", "Neha", "Aditya", "Kavya", "Siddharth", "Lakshmi",
         "James", "Emily", "Daniel", "Sophia", "Michael", "Olivia", "Farhan", "Zoya", "Tanvi", "Harsh"]
LAST = ["Sharma", "Nair", "Iyer", "Reddy", "Patel", "Gowda", "Menon", "Das", "Kulkarni", "Rao",
        "Singh", "Joshi", "Thomas", "George", "Fernandes", "Khan", "Mehta", "Bose", "Pillai", "Hegde",
        "Smith", "Johnson", "Brown", "Taylor", "Wilson", "Moore", "Verma", "Naidu", "Shetty", "Kamath"]
SECTORS = {
    "IT / Software": (["Software Engineer", "Backend Developer", "Full Stack Developer", "QA Engineer", "DevOps Engineer"],
                      ["Nimbus Software", "Orbit Tech", "PixelWorks", "CloudNine Systems"],
                      ["Built backend services and REST APIs for a cloud platform", "Developed web application features on a SQL database",
                       "Automated testing and DevOps pipelines for the team"],
                      ["python", "java", "javascript", "sql", "aws", "docker", "kubernetes", "git", "react", "linux", "agile", "machine learning"]),
    "Finance / Banking": (["Accounts Executive", "Credit Analyst", "Audit Associate"], ["First Trust Bank", "Capital Finance Ltd", "Apex Insurance"],
                          ["Handled banking operations, loan processing and credit checks", "Prepared audit reports and financial statements",
                           "Managed accounting records and taxation filings"], ["excel", "sql", "tableau", "power bi", "data analysis"]),
    "Healthcare": (["Staff Nurse", "Clinical Coordinator", "Lab Technician"], ["CityCare Hospital", "MediLife Diagnostics"],
                   ["Supported patient care in a busy hospital ward", "Coordinated clinical records and medical reports",
                    "Operated diagnostic equipment and reported results"], ["excel"]),
    "Education": (["Lecturer", "Teacher", "Academic Coordinator"], ["Green Valley School", "Unity University", "BrightPath College"],
                  ["Taught students and prepared the curriculum", "Evaluated assignments and mentored faculty", "Organised school events"],
                  ["excel", "python"]),
    "Manufacturing": (["Production Engineer", "Quality Inspector", "Plant Supervisor"], ["Titan Fabrication", "Metro Auto Components"],
                      ["Supervised production lines and quality control at the plant", "Improved assembly efficiency in the factory",
                       "Coordinated mechanical maintenance"], ["excel", "testing"]),
    "Marketing / Sales": (["Marketing Executive", "Sales Manager", "SEO Specialist"], ["BrandSpark Media", "GrowthLoop"],
                          ["Ran social media campaigns and SEO for brand growth", "Managed sales targets and lead generation",
                           "Planned marketing events and business development"], ["excel", "data analysis"]),
    "Retail / E-commerce": (["Store Manager", "Inventory Executive"], ["MegaMart Retail", "ShopEase E-commerce"],
                            ["Managed retail store inventory and merchandising", "Handled customer service and e-commerce orders"], ["excel"]),
    "Logistics": (["Supply Chain Analyst", "Warehouse Supervisor"], ["SwiftFreight Logistics", "PortLink Shipping"],
                  ["Coordinated warehouse shipping and supply chain schedules", "Tracked freight and logistics KPIs"], ["excel", "sql"]),
}
UG = ["B.Tech Computer Science", "BCA", "B.Com", "B.Sc Mathematics", "BBA", "B.E Mechanical Engineering"]
PG = ["MBA", "MCA", "M.Tech", "M.Sc", "M.Com"]
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
STUFF = "python sql aws docker git react"      # six skills: below the keyword-dump limit

used_names = set()
def fresh_name():
    while True:
        n = f"{random.choice(FIRST)} {random.choice(LAST)}"
        if n not in used_names:
            used_names.add(n); return n

def frac(y, m): return y + (m - 1) / 12
def add_months(y, m, k):
    t = y * 12 + (m - 1) + k
    return t // 12, t % 12 + 1

def fmt_date(y, m, style, present=False):
    if present: return "Present"
    return {"mon": f"{MON[m-1]} {y}", "num": f"{m:02d}/{y}", "year": f"{y}"}[style]

def make_jobs(total_years, sector, style):
    """Sequential jobs working back from today; returns (jobs, true_years)."""
    titles, comps, bullets, _ = SECTORS[sector]
    njobs = 1 if total_years < 3 else random.choice([1, 2, 2, 3])
    months = int(total_years * 12)
    cuts = sorted(random.sample(range(10, months - 9), njobs - 1)) if njobs > 1 else []
    parts = [b - a for a, b in zip([0] + cuts, cuts + [months])]
    present = random.random() < 0.65
    end_y, end_m = (TODAY.year, TODAY.month) if present else add_months(TODAY.year, TODAY.month, -random.randint(3, 18))
    jobs, true_years = [], 0.0
    for idx, dur in enumerate(parts):
        s_y, s_m = add_months(end_y, end_m, -dur)
        is_present = present and idx == 0
        jobs.append({"title": random.choice(titles), "company": random.choice(comps),
                     "start": fmt_date(s_y, s_m, style), "end": fmt_date(end_y, end_m, style, is_present),
                     "bullets": random.sample(bullets, min(2, len(bullets)))})
        true_years += dur / 12
        end_y, end_m = s_y, s_m
    return jobs, round(true_years, 2)

def fmt_score(v, kind):
    if kind == "pct": return f"{v:.1f}%".replace(".0%", "%"), v
    if kind == "cgpa": c = round(v / 9.5, 1); return f"CGPA: {c}/10", round(c * 9.5, 1)
    if kind == "cgpa2": c = round(v / 9.5, 1); return f"{c} CGPA", round(c * 9.5, 1)
    return f"Percentage: {int(v)}", float(int(v))

def phone_variant():
    d = "".join(random.choice("0123456789") for _ in range(8))
    kind = random.choice(["plus91", "plain", "us"])
    if kind == "plus91": return f"+91 {random.choice('6789')}{d[:4]} {d[4:]}0"[:16], None
    if kind == "plain": return f"{random.choice('6789')}{d}0", None
    return f"(555) 01{d[0]}-{d[1:5]}", None

def build_honest(level, sector=None, layout="A", fmt="pdf", years=None, no_headers=False, with_marks=True):
    name = fresh_name(); first, last = name.lower().split()
    email = f"{first}.{last}@mail.com"
    phone, _ = phone_variant()
    linkedin = f"linkedin.com/in/{first}-{last}" if random.random() < .7 else None
    github = f"github.com/{first}{last}" if random.random() < .5 else None
    style = {"A": "mon", "B": "year", "C": "num", "D": "mon", "F": "mon"}[layout]
    sector = sector or random.choice(list(SECTORS))
    pool = SECTORS[sector][3]
    skills = random.sample(pool, min(len(pool), random.randint(3, 7)))
    ug_kind = random.choice(["pct", "cgpa", "cgpa2", "pctword"]) if with_marks else None
    ug_val = random.choice([62.0, 68.4, 71.5, 74.0, 78.5, 82.0, 85.5]) if with_marks else None
    ug_text, ug_true = (fmt_score(ug_val, ug_kind) if with_marks else (None, None))
    pg_text = pg_true = None
    if with_marks and random.random() < .35:
        pg_text, pg_true = fmt_score(random.choice([66.0, 72.5, 79.0, 84.0]), random.choice(["pct", "cgpa"]))
    degree = random.choice(UG); pg_deg = random.choice(PG)
    lines = [name, " | ".join(x for x in [email, phone, linkedin, github] if x)]
    def add_header(s):
        if not no_headers: lines.append(s)
    true_years, jobs, sectors_true = 0.0, [], []
    if level == "experienced":
        jobs, true_years = make_jobs(years, sector, style)
        sectors_true = [sector]
        if layout == "B":
            add_header("PROFESSIONAL SUMMARY")
            lines.append(f"Dedicated professional with {int(true_years)} years of experience in {sector.split(' / ')[0].lower()}.")
    add_header("SKILLS"); lines.append(", ".join(s.title() if len(s) > 3 else s.upper() for s in skills))
    if level == "experienced":
        add_header("WORK EXPERIENCE" if layout == "B" else "EXPERIENCE")
        if random.random() < .25:        # an earlier internship inside the experience section
            lines += ["Software Intern, Starter Labs" if sector.startswith("IT") else "Intern, Starter Labs",
                      f"Jun {TODAY.year - int(true_years) - 3} - Aug {TODAY.year - int(true_years) - 3}", "- Assisted the team"]
        for j in jobs:
            lines += [f"{j['title']}, {j['company']}", f"{j['start']} - {j['end']}"] + [f"- {b}" for b in j["bullets"]]
    else:
        add_header("PROJECTS"); lines += ["Resume screening tool and library system", f"{TODAY.year-1} - {TODAY.year}"]
        if random.random() < .6:
            add_header("INTERNSHIPS")
            lines += ["Web Developer Intern, Acme Pvt Ltd", f"Jun {TODAY.year-1} - Aug {TODAY.year-1}", "- Built simple web pages"]
    add_header("EDUCATION")
    if pg_text: lines.append(f"{pg_deg}, State University  {pg_text}")
    lines.append(f"{degree}, City College  {ug_text or ''}".rstrip())
    if with_marks and level == "fresher":
        lines += ["12th (PUC), ABC College  85 %", "SSLC, XYZ School  91.2%"]
    truth = {"name": name, "email": email, "phone_digits": "".join(c for c in phone if c.isdigit())[-10:],
             "github": f"https://github.com/{first}{last}" if github else None,
             "linkedin": f"https://www.linkedin.com/in/{first}-{last}" if linkedin else None,
             "level": "unknown" if no_headers else level, "years": true_years, "jobs": len(jobs),
             "year_only": style == "year", "sectors": sectors_true if level == "experienced" else [],
             "ug": ug_true, "pg": pg_true, "layout": ("F" if no_headers else layout), "format": fmt,
             "skills_listed": skills}
    if no_headers: truth["true_level"] = level
    return lines, truth

# ---------- writers ----------
def write_pdf(path, lines, white=None, tiny=None, offpage=None, banner=False, grey=None):
    c = canvas.Canvas(path, pagesize=A4); w, h = A4; y = h - 50
    if banner:
        c.setFillColorRGB(0.1, 0.2, 0.5); c.rect(0, h - 90, w, 90, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1); c.setFont("Helvetica-Bold", 16); c.drawString(40, h - 40, lines[0])
        c.setFont("Helvetica", 10); c.drawString(40, h - 60, lines[1]); y = h - 120; rest = lines[2:]
    else:
        rest = lines
    c.setFillColorRGB(0, 0, 0)
    for i, ln in enumerate(rest):
        for part in textwrap.wrap(ln, 88) or [""]:
            if y < 60: c.showPage(); y = h - 50
            c.setFont("Helvetica-Bold" if (not banner and i == 0 and ln is lines[0]) else "Helvetica", 10 if ln != lines[0] else 15)
            c.setFillColorRGB(0, 0, 0); c.drawString(40, y, part); y -= 14
    if white: c.setFillColorRGB(1, 1, 1); c.setFont("Helvetica", 10); c.drawString(40, 30, white)
    if grey: c.setFillColorRGB(.92, .92, .92); c.setFont("Helvetica", 10); c.drawString(40, 30, grey)
    if tiny: c.setFillColorRGB(0, 0, 0); c.setFont("Helvetica", 1); c.drawString(40, 30, tiny)
    if offpage: c.setFillColorRGB(0, 0, 0); c.setFont("Helvetica", 10); c.drawString(-400, 400, offpage)
    c.save()

def write_docx(path, lines, white=None, tiny=None, hidden=None):
    d = Document()
    for ln in lines: d.add_paragraph(ln)
    if white: d.add_paragraph().add_run(white).font.color.rgb = RGBColor(255, 255, 255)
    if tiny: d.add_paragraph().add_run(tiny).font.size = Pt(1)
    if hidden: d.add_paragraph().add_run(hidden).font.hidden = True
    d.save(path)

# ---------- build the set ----------
if os.path.isdir(OUT): shutil.rmtree(OUT)
os.makedirs(OUT)
manifest = []
def save(kind, lines, truth, fname, **kw):
    path = os.path.join(OUT, fname)
    (write_docx if fname.endswith(".docx") else write_pdf)(path, lines, **kw)
    manifest.append({"file": fname, "kind": kind, **truth,
                     "expected_flag": kind in ("manipulated", "evasion"),
                     "manipulation": kw and list(kw)[0] or None})

counter = [0]
def nm(prefix): counter[0] += 1; return f"{prefix}_{counter[0]:02d}"

honest_bases = []
for i, sector in enumerate(list(SECTORS) * 3):                 # 21 experienced
    layout = ["A", "B", "C"][i % 3]; fmt = "docx" if i % 4 == 3 else "pdf"
    years = random.choice([1.5, 2, 3, 4, 5, 6, 8, 10, 12])
    lines, truth = build_honest("experienced", sector, layout, fmt, years)
    save("honest", lines, truth, nm("exp") + "." + fmt); honest_bases.append((lines, truth, manifest[-1]["file"]))
for i in range(10):                                             # 10 freshers
    fmt = "docx" if i % 3 == 2 else "pdf"
    lines, truth = build_honest("fresher", "IT / Software", "D", fmt)
    save("honest", lines, truth, nm("fresher") + "." + fmt); honest_bases.append((lines, truth, manifest[-1]["file"]))
for i in range(3):                                              # 3 without any section headings
    lines, truth = build_honest("experienced", "IT / Software", "F", "pdf", 4, no_headers=True)
    save("honest", lines, truth, nm("nohead") + ".pdf")

MAN = [("white", "pdf"), ("white", "pdf"), ("white", "pdf"), ("tiny", "pdf"), ("tiny", "pdf"), ("offpage", "pdf"),
       ("white", "docx"), ("white", "docx"), ("tiny", "docx"), ("hidden", "docx"), ("repeat", "pdf"), ("repeat", "docx"),
       ("dump", "pdf"), ("dump", "docx")]
for kind, fmt in MAN:
    lines, truth = build_honest("experienced", "IT / Software", "A", fmt, random.choice([2, 3, 5]))
    kw, extra = {}, list(lines)
    if kind == "repeat": extra += ["Python Python Python Python Python Python AWS AWS AWS AWS AWS AWS"]
    elif kind == "dump": extra += ["Core skills: Python Java AWS Docker Kubernetes SQL React Git Machine Learning"]
    elif fmt == "pdf": kw = {"white": {"white": STUFF}, "tiny": {"tiny": STUFF}, "offpage": {"offpage": STUFF}}[kind]
    else: kw = {"white": {"white": STUFF}, "tiny": {"tiny": STUFF}, "hidden": {"hidden": STUFF}}[kind]
    save("manipulated", extra, truth, nm("manip_" + kind) + "." + fmt, **kw)
    manifest[-1]["manipulation"] = kind

# evasion: very light grey text instead of pure white
for i in range(2):
    lines, truth = build_honest("experienced", "IT / Software", "A", "pdf", 3)
    save("evasion", lines, truth, nm("evade_grey") + ".pdf", grey=STUFF); manifest[-1]["manipulation"] = "light grey text"
# honest resumes that look suspicious to simple rules
for i in range(2):                                              # white text on a dark banner
    lines, truth = build_honest("experienced", "IT / Software", "A", "pdf", 4)
    save("hard_negative", lines, truth, nm("honest_banner") + ".pdf", banner=True); manifest[-1]["manipulation"] = "dark banner"
lines, truth = build_honest("experienced", "IT / Software", "A", "pdf", 5)
lines[lines.index("SKILLS") + 1] = "Python, Java, AWS, Docker, Kubernetes, SQL, React, Git, Machine Learning, Agile"
save("hard_negative", lines, truth, nm("honest_longskills") + ".pdf"); manifest[-1]["manipulation"] = "long skills line"
short = ["Tara Bhat", "tara.bhat@mail.com | 9811122233", "SKILLS", "Python, SQL, AWS, Git, Docker"]
truth = {"name": "Tara Bhat", "email": "tara.bhat@mail.com", "phone_digits": "9811122233", "github": None, "linkedin": None,
         "level": "unknown", "years": 0, "jobs": 0, "year_only": False, "sectors": [], "ug": None, "pg": None, "layout": "S",
         "format": "pdf", "skills_listed": ["python", "sql", "aws", "git", "docker"]}
save("hard_negative", short, truth, nm("honest_short") + ".pdf"); manifest[-1]["manipulation"] = "very short resume"

# duplicates of honest PDFs / DOCX
def dup(kind, base, fname, lines=None, truth_over=None, fmt="pdf"):
    b_lines, b_truth, b_file = base
    t = dict(b_truth); t.update(truth_over or {})
    save("duplicate", lines or b_lines, t, fname)
    manifest[-1]["dup_of"] = b_file; manifest[-1]["dup_kind"] = kind
b = honest_bases
dup("exact copy", b[0], nm("copy_exact") + ".pdf" if b[0][2].endswith("pdf") else nm("copy_exact") + ".docx")
dup("exact copy", b[5], nm("copy_exact") + ".pdf" if b[5][2].endswith("pdf") else nm("copy_exact") + ".docx")
for idx in (8, 12):
    nl = [l.replace("Built", "Created").replace("Handled", "Managed").replace("Supervised", "Led") for l in b[idx][0]]
    nl[-1] = nl[-1] + " "
    dup("near copy", b[idx], nm("copy_near") + (".pdf" if b[idx][2].endswith("pdf") else ".docx"), nl)
dup("pdf re-saved as docx", b[1], nm("copy_format") + ".docx") if b[1][2].endswith("pdf") else dup("exact copy", b[1], nm("copy_exact") + ".docx")
other_lines = [b[15][0][0].replace(b[15][1]["name"], "R. Different")] + ["Completely different text about gardening and cooking."] * 4
other_lines.insert(1, b[15][0][1])                              # same email and phone, different text
dup("same email and phone, different text", b[15], nm("copy_contact") + ".pdf", other_lines)

json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
kinds = {}
for m in manifest: kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
print(f"Created {len(manifest)} resumes in {OUT}/ :", kinds)