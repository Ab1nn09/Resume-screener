import os
import re
import tempfile

from flask import Flask, render_template, request

from screener import screen_files

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32 MB total
MAX_FILES = 20


def parse_keywords(raw):
    """Turn 'python, AWS, docker' into ['python', 'aws', 'docker']."""
    seen, keywords = set(), []
    for part in re.split(r"[,\n]", raw):
        k = part.strip().lower()
        if k and k not in seen:
            seen.add(k)
            keywords.append(k)
    return keywords[:30]


@app.errorhandler(413)
def too_large(e):
    return render_template(
        "index.html", job="", keywords="",
        error="Files are too large. Keep the total under 32 MB."), 413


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

    # Files live in a temporary folder that is deleted after screening.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        files = []
        for i, f in enumerate(uploads):
            ext = os.path.splitext(f.filename)[1].lower()
            if not re.fullmatch(r"\.[a-z0-9]{1,5}", ext):
                ext = ".unknown"
            path = os.path.join(tmp, f"resume_{i}{ext}")  # never use the user's name on disk
            f.save(path)
            files.append((f.filename, path))
        report = screen_files(job, parse_keywords(raw_keywords), files)

    return render_template("index.html", job=job,
                           keywords=raw_keywords, report=report)


if __name__ == "__main__":
    app.run(debug=False)