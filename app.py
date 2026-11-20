import json
import os
import re
import shutil
import time
import uuid

from flask import Flask, abort, redirect, render_template, request, url_for
from filters import apply_filters, available_sectors, parse_filters
from screener import screen_files

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024  # 64 MB total
MAX_FILES = 50

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SESSIONS_DIR = os.path.join(BASE_DIR, "sessions")
SESSION_TTL_HOURS = 24
SESSION_ID_PATTERN = re.compile(r"[0-9a-f]{32}")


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
    with open(os.path.join(session_path(sid), "data.json"), "w",
              encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_session(sid):
    path = os.path.join(session_path(sid), "data.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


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


# ---------- Routes ----------
@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        return render_template("index.html", job="", keywords="")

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
                       "raw_keywords": raw_keywords, "report": report})
    return redirect(url_for("results", sid=sid))


@app.route("/results/<sid>")
def results(sid):
    data = load_session(sid)
    if data is None:
        abort(404)
    report = dict(data["report"])
    sectors = available_sectors(report["results"])
    flt = parse_filters(request.args, sectors)
    report["results"] = apply_filters(report["results"], flt)
    return render_template("index.html", job=data["job"],
                           keywords=data["raw_keywords"], report=report,
                           sid=sid, flt=flt, sectors_available=sectors)


if __name__ == "__main__":
    app.run(debug=False)