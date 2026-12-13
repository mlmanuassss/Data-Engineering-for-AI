# make_docs.py: writes the help centre as real files in five formats (companion repo: ch12)
import os, shutil
from docs_spec import *
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
import docx

def write_all(folder="docs"):
    shutil.rmtree(folder, ignore_errors=True); os.makedirs(folder)
    styles = getSampleStyleSheet()
    for d in DOCS:
        path = f"{folder}/{d['id']}.{d['fmt']}"
        if d["fmt"] == "html":
            body = "".join(f"<h2>{h}</h2><p>{t}</p>" for h, t in d["sections"])
            open(path, "w").write(
                f"<html><head><title>{d['title']}</title><script>var track=1;</script>"
                f"<style>nav{{color:blue}}</style></head><body>"
                f"<nav>{BOILER_HTML_NAV}</nav><main><h1>{d['title']}</h1>"
                f"<p class='updated'>Last updated {d['date']}</p>{body}</main>"
                f"<footer>{BOILER_HTML_FOOT}</footer></body></html>")
        elif d["fmt"] == "md":
            open(path, "w").write(f"# {d['title']}\n\n" + "\n\n".join(
                f"## {h}\n\n{t}" for h, t in d["sections"]) + "\n")
        elif d["fmt"] == "docx":
            doc = docx.Document(); doc.add_heading(d["title"], 0)
            for h, t in d["sections"]:
                if h == "TABLE":
                    table = doc.add_table(rows=len(t), cols=2)
                    for i, row in enumerate(t):
                        for j, cell in enumerate(row): table.cell(i, j).text = cell
                else:
                    doc.add_heading(h, 1); doc.add_paragraph(t)
            doc.save(path)
        elif d["fmt"] == "pdf":
            def page(canvas, pdf_doc):
                canvas.saveState(); canvas.setFont("Helvetica", 8)
                canvas.drawString(50, 810, BOILER_PDF_HEAD)
                canvas.drawString(250, 30, f"Page {pdf_doc.page} of 1  |  Harbor and Home Ltd")
                canvas.restoreState()
            story = [Paragraph(d["title"], styles["Title"])]
            for h, t in d["sections"]:
                story += [Paragraph(h, styles["Heading2"]), Paragraph(t, styles["BodyText"]),
                          Spacer(1, 8)]
            SimpleDocTemplate(path, pagesize=A4).build(story, onFirstPage=page,
                                                       onLaterPages=page)
    # one page that is only a picture of text, as a scanner makes it
    from PIL import Image, ImageDraw
    from reportlab.pdfgen import canvas as rl
    img = Image.new("RGB", (900, 300), "white")
    ImageDraw.Draw(img).text((20, 20), "Size guide: lamps 30 to 45 cm tall", fill="black")
    img.save("/tmp/scan.png")
    c = rl.Canvas(f"{folder}/size_guide_scan.pdf", pagesize=A4)
    c.drawImage("/tmp/scan.png", 50, 500, width=450, height=150); c.save()
    open(f"{folder}/faq_misc.txt", "w").write(
        "Harbor and Home quick answers\n\nWe are an online shop for home and garden goods.\n"
        "Our warehouse ships every working day.\n")
