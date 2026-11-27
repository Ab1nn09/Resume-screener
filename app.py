import json
import os
import re
import shutil
import time
import uuid

from flask import (Flask, abort, redirect, render_template, request,
                   send_from_directory, url_for)

from filters import apply_filters, available_sectors, parse_filters
from screener import screen_files

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024  # 64 MB total
MAX_FILES = 50

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SESSIONS_DIR = os.path.join(BASE_DIR, "sessions")
SESSION_TTL_HOURS = 24
SESSION_ID_PATTERN = re.compile(r"[0-9a-f]{32}")
STORED_PATTERN = re.compile(r"resume_\d{1,3}\.(?:pdf|docx)")
STATUSES = ("accepted", "rejected", "pending")
NOTE_MAX = 300


def parse_keywords(raw):
    """Turn 'python, AWS, docker' into ['python', 'aws', 'docker']."""
    seen, keywords = set(), []
    for part in re.split(r"[,\n]", raw):
        k = part.strip().lower()
        if k and k not in seen:
            seen.add(k)
            keywords.append(k)
    return keywords[:30]


# ---------- Session storage ----------
def session_path(sid):
    """Folder for one screening session. Rejects anything that is not a
    32-character hex id, so a crafted URL can never point outside it."""
    if not SESSION_ID_PATTERN.fullmatch(sid):
        abort(404)
    return os.path.join(SESSIONS_DIR, sid)


def cleanup_old_sessions():
    """Delete session folders older than SESSION_TTL_HOURS."""
    if not os.path.isdir(SESSIONS_DIR):
        return
    limit = time.time() - SESSION_TTL_HOURS * 3600
    for name in os.listdir(SESSIONS_DIR):
        folder = os.path.join(SESSIONS_DIR, name)
        if os.path.isdir(folder) and os.path.getmtime(folder) < limit:
            shutil.rmtree(folder, ignore_errors=True)


def save_session(sid, data):
    folder = session_path(sid)
    with open(os.path.join(folder, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.utime(folder, None)            # activity keeps the session alive


def load_session(sid):
    path = os.path.join(session_path(sid), "data.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_or_404(sid):
    data = load_session(sid)
    if data is None:
        abort(404)
    return data


def find_item(report, stored, groups=("results", "duplicates", "flagged")):
    """Find a resume by its stored file name, but only among known items."""
    for group in groups:
        for item in report[group]:
            if item.get("stored") == stored:
                return item
    return None


def filter_params(source, report):
    """Validated filter choices, to carry them from page to page."""
    flt = parse_filters(source, available_sectors(report["results"]))
    params = {}
    if flt["active"]:
        params["level"] = flt["level"]
        if flt["sectors"]:
            params["sector"] = flt["sectors"]
    return params


def unique_names(names):
    """Make display names unique: 'cv.pdf', 'cv (2).pdf', ..."""
    seen, result = {}, []
    for name in names:
        if name in seen:
            seen[name] += 1
            base, ext = os.path.splitext(name)
            result.append(f"{base} ({seen[name]}){ext}")
        else:
            seen[name] = 1
            result.append(name)
    return result


@app.errorhandler(413)
def too_large(e):
    return render_template(
        "index.html", job="", keywords="",
        error="Files are too large. Keep the total under 64 MB."), 413


@app.errorhandler(404)
def not_found(e):
    return render_template(
        "index.html", job="", keywords="",
        error="That page or screening session was not found."), 404


# ---------- Upload and results ----------
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        job, kw = "", ""
        previous = request.args.get("from", "")      # "Edit job & screen again"
        if SESSION_ID_PATTERN.fullmatch(previous):
            old = load_session(previous)
            if old:
                job, kw = old["job"], old["raw_keywords"]
        return render_template("index.html", job=job, keywords=kw)

    job = request.form.get("job", "").strip()
    raw_keywords = request.form.get("keywords", "")
    uploads = [f for f in request.files.getlist("resumes") if f.filename]

    error = None
    if not job:
        error = "Please paste the job description."
    elif not uploads:
        error = "Please upload at least one resume."
    elif len(uploads) > MAX_FILES:
        error = f"Please upload at most {MAX_FILES} resumes at a time."
    if error:
        return render_template("index.html", job=job,
                               keywords=raw_keywords, error=error)

    cleanup_old_sessions()

    # Each screening gets its own folder, so the results page can be
    # reopened, filtered and shortlisted later.
    sid = uuid.uuid4().hex
    files_dir = os.path.join(session_path(sid), "files")
    os.makedirs(files_dir)

    display_names = unique_names([f.filename for f in uploads])
    files, stored = [], {}
    for i, (f, display) in enumerate(zip(uploads, display_names)):
        ext = os.path.splitext(f.filename)[1].lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,5}", ext):
            ext = ".unknown"
        stored_name = f"resume_{i}{ext}"      # never use the user's name on disk
        path = os.path.join(files_dir, stored_name)
        f.save(path)
        files.append((display, path))
        stored[display] = stored_name

    report = screen_files(job, parse_keywords(raw_keywords), files)
    for key in ("results", "duplicates", "flagged", "unreadable"):
        for item in report[key]:
            item["stored"] = stored[item["file"]]

    save_session(sid, {"created": time.time(), "job": job,
                       "raw_keywords": raw_keywords, "report": report,
                       "shortlist": [], "decisions": {}})
    return redirect(url_for("results", sid=sid))


@app.route("/results/<sid>")
def results(sid):
    data = load_or_404(sid)
    report = dict(data["report"])
    sectors = available_sectors(report["results"])
    flt = parse_filters(request.args, sectors)
    report["results"] = apply_filters(report["results"], flt)
    return render_template("results.html", job=data["job"],
                           keywords=data["raw_keywords"], report=report,
                           sid=sid, flt=flt, sectors_available=sectors,
                           shortlist=data.get("shortlist", []))


# ---------- Shortlist and review ----------
@app.route("/results/<sid>/shortlist", methods=["POST"])
def shortlist(sid):
    data = load_or_404(sid)
    valid = {r["stored"] for r in data["report"]["results"]}
    data["shortlist"] = [p for p in dict.fromkeys(request.form.getlist("pick"))
                         if p in valid]          # only ranked resumes
    save_session(sid, data)
    params = filter_params(request.form, data["report"])
    return redirect(url_for("review", sid=sid, **params))


@app.route("/review/<sid>")
def review(sid):
    data = load_or_404(sid)
    report = data["report"]
    picked = set(data.get("shortlist", []))
    decisions = data.get("decisions", {})
    candidates = []
    for r in report["results"]:                  # keep the ranking order
        if r["stored"] in picked:
            c = dict(r)
            c["decision"] = decisions.get(r["stored"],
                                          {"status": "pending", "note": ""})
            candidates.append(c)
    counts = {s: sum(1 for c in candidates if c["decision"]["status"] == s)
              for s in STATUSES}
    params = filter_params(request.args, report)
    return render_template("review.html", sid=sid, candidates=candidates,
                           counts=counts, params=params,
                           back_url=url_for("results", sid=sid, **params),
                           saved=request.args.get("saved") == "1")


@app.route("/review/<sid>/decide", methods=["POST"])
def decide(sid):
    data = load_or_404(sid)
    decisions = data.setdefault("decisions", {})
    for stored in data.get("shortlist", []):
        status = request.form.get(f"status__{stored}", "pending")
        if status not in STATUSES:
            status = "pending"
        note = request.form.get(f"note__{stored}", "").strip()[:NOTE_MAX]
        decisions[stored] = {"status": status, "note": note}
    save_session(sid, data)
    params = filter_params(request.form, data["report"])
    return redirect(url_for("review", sid=sid, saved=1, **params))

# ---------- Comparison ----------
MAX_COMPARE = 3


@app.route("/compare/<sid>")
def compare(sid):
    data = load_or_404(sid)
    report = data["report"]
    by_stored = {r["stored"]: r for r in report["results"]}
    chosen = [s for s in dict.fromkeys(request.args.getlist("c"))
              if s in by_stored][:MAX_COMPARE]          # ranked resumes only
    decisions = data.get("decisions", {})
    cols = []
    for s in chosen:
        col = dict(by_stored[s])
        col["decision"] = decisions.get(s, {"status": "pending", "note": ""})
        cols.append(col)

    if len(cols) >= 2:
        scores = [c["score"] for c in cols]
        years = [c["profile"].get("experience_years") or 0 for c in cols]
        for c in cols:
            others = set()
            for o in cols:
                if o is not c:
                    others.update(o["matched"])
            c["unique"] = [k for k in report["keywords"]
                           if k in c["matched"] and k not in others]
            # a "best" marker only means something when the values differ
            c["best_score"] = len(set(scores)) > 1 and c["score"] == max(scores)
            c["best_years"] = (len(set(years)) > 1 and max(years) > 0
                               and (c["profile"].get("experience_years") or 0) == max(years))

    params = filter_params(request.args, report)
    return render_template("compare.html", sid=sid, cols=cols,
                           keywords=report["keywords"],
                           back_url=url_for("review", sid=sid, **params))
# ---------- Reading resumes ----------
@app.route("/file/<sid>/<stored>")
def resume_file(sid, stored):
    data = load_or_404(sid)
    item = find_item(data["report"], stored) if STORED_PATTERN.fullmatch(stored) else None
    if item is None:
        abort(404)
    is_pdf = stored.endswith(".pdf")
    return send_from_directory(os.path.join(session_path(sid), "files"),
                               stored, as_attachment=not is_pdf,
                               download_name=item["file"])


@app.route("/read/<sid>/<stored>")
def reader(sid, stored):
    data = load_or_404(sid)
    item = find_item(data["report"], stored) if STORED_PATTERN.fullmatch(stored) else None
    if item is None:
        abort(404)
    return render_template("reader.html", sid=sid, item=item,
                           is_pdf=stored.endswith(".pdf"),
                           file_url=url_for("resume_file", sid=sid, stored=stored))


if __name__ == "__main__":
    app.run(debug=False)