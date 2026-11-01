import os
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter

def draw_visible_resume_sections(c):
    """Draws the standard, visible resume sections for the fictional applicant."""
    # Header
    c.setFillColorRGB(0, 0, 0)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, 740, "Jordan Doe")
    
    c.setFont("Helvetica", 10)
    c.drawString(50, 725, "fake.jordan.doe@example.com | (555) 019-8372 | Fakeville, CA")
    
    # Summary
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 690, "Summary")
    c.setFont("Helvetica", 10)
    c.drawString(50, 675, "Motivated Software Engineer with a passion for developing scalable web applications")
    c.drawString(50, 660, "and improving backend infrastructure. Strong problem-solving skills and highly adaptable.")
    
    # Skills
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 620, "Skills")
    c.setFont("Helvetica", 10)
    c.drawString(50, 605, "Languages: Python, JavaScript, SQL")
    c.drawString(50, 590, "Frameworks/Tools: Django, React, Git, PostgreSQL")
    
    # Experience
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 550, "Experience")
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, 535, "Software Engineer | TechFictional Inc. | 2021 - Present")
    c.setFont("Helvetica", 10)
    c.drawString(60, 520, "• Developed and maintained REST APIs serving 10k+ daily users.")
    c.drawString(60, 505, "• Optimized database queries, reducing load times by 25%.")
    
    # Education
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 465, "Education")
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, 450, "B.S. Computer Science | University of Examples | 2017 - 2021")

def main():
    # Ensure the Samples directory exists
    output_dir = "Samples"
    os.makedirs(output_dir, exist_ok=True)
    
    keywords = "Python Java AWS Docker Kubernetes machine learning leadership agile teamwork communication"
    
    # ---------------------------------------------------------
    # File 1: Hidden-test1.pdf (White Text)
    # ---------------------------------------------------------
    file1_path = os.path.join(output_dir, "Hidden-test1.pdf")
    c1 = canvas.Canvas(file1_path, pagesize=letter)
    
    draw_visible_resume_sections(c1)
    
    # Hidden text technique 1: White text on white background
    c1.setFillColorRGB(1, 1, 1)  # White color
    c1.setFont("Helvetica", 10)  # Normal font size
    c1.drawString(50, 30, keywords)
    
    c1.save()
    print(f"Created: {file1_path} (Technique: White text)")
    
    # ---------------------------------------------------------
    # File 2: Hidden-test2.pdf (1pt Black Text)
    # ---------------------------------------------------------
    file2_path = os.path.join(output_dir, "Hidden-test2.pdf")
    c2 = canvas.Canvas(file2_path, pagesize=letter)
    
    draw_visible_resume_sections(c2)
    
    # Hidden text technique 2: 1pt black text 
    c2.setFillColorRGB(0, 0, 0)  # Black color
    c2.setFont("Helvetica", 1)   # 1pt font size
    c2.drawString(50, 30, keywords)
    
    c2.save()
    print(f"Created: {file2_path} (Technique: 1pt font size)")

if __name__ == "__main__":
    main()