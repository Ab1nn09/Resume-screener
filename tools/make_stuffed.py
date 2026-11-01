import os
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

os.makedirs("Samples", exist_ok=True)
c = canvas.Canvas("Samples/Stuffed-test3.pdf", pagesize=letter)
c.setFont("Helvetica-Bold", 16)
c.drawString(50, 740, "Jordan Lee")
c.setFont("Helvetica", 11)
c.drawString(50, 720, "Software Engineer | jordan.lee@email.com")
c.drawString(50, 690, "Experienced in Python Python Python Java AWS AWS Docker Docker")
c.drawString(50, 672, "Kubernetes machine learning machine learning React SQL Git Agile")
c.drawString(50, 654, "Python Java AWS Docker Kubernetes Python Java AWS Docker Kubernetes")
c.drawString(50, 620, "Worked on a web project and helped the team deliver features.")
c.save()
print("Created: Samples/Stuffed-test3.pdf")