import os
from docx import Document
from docx.shared import Pt, RGBColor

os.makedirs("Samples", exist_ok=True)
KEYWORDS = ("Python Java AWS Docker Kubernetes machine learning "
            "leadership agile teamwork communication")


def base_resume(name):
    doc = Document()
    doc.add_heading(name, level=1)
    doc.add_paragraph("Software Engineer | email@example.com")
    doc.add_heading("Summary", level=2)
    doc.add_paragraph("Developer who built web applications and worked in a small team.")
    doc.add_heading("Skills", level=2)
    doc.add_paragraph("Python, SQL, Git")
    return doc


base_resume("Sam Rivera").save("Samples/Docx-clean.docx")

d2 = base_resume("Taylor Brooks")
d2.add_paragraph().add_run(KEYWORDS).font.color.rgb = RGBColor(255, 255, 255)
d2.save("Samples/Docx-hidden-white.docx")

d3 = base_resume("Morgan Lee")
d3.add_paragraph().add_run(KEYWORDS).font.size = Pt(1)
d3.save("Samples/Docx-hidden-tiny.docx")

print("Created 3 Word test files in Samples/")