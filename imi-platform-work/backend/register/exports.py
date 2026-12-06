"""The Reports tab's own files (Louis's design: "Staffing-gap report (Excel)", "Non-compliance report (PDF)", "Morning report (PDF)"): one
table model, saved as PDF, Excel or Word, always A4, with the FSA name, the title, what the report covers and when it was made. The same
libraries as the report engine (reports.exports): reportlab, openpyxl, python-docx.

A file model: {"title", "lines": [text], "columns": [text], "rows": [[cell, ...]], "notes": [text], "name": file name without extension}.
"""
import io
import re
from xml.sax.saxutils import escape

FSA = "Food Safety Agency"
SYSTEM = "Independent Meat Inspection (IMI)"
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
TEAL = "007890"


def _name(model, ext):
    base = re.sub(r"[^A-Za-z0-9-]+", "-", model["name"]).strip("-")[:120] or "IMI-report"
    return f"{base}.{ext}"


def to_pdf(model):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    teal = colors.HexColor("#" + TEAL)
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=8.5, leading=10.5)
    small = ParagraphStyle("s", parent=base, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#6D6D6D"))
    cell = ParagraphStyle("c", parent=base, fontSize=7.5, leading=9)
    head = ParagraphStyle("h", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)
    brand = ParagraphStyle("br", parent=base, fontName="Helvetica-Bold", fontSize=10, textColor=teal)
    title = ParagraphStyle("t", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=16, spaceBefore=2, spaceAfter=4)

    def P(text, style):
        return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=13 * mm, bottomMargin=14 * mm,
                            title=model["title"], author=FSA, subject="IMI report", creator="IMI platform")
    story = [P(f"{FSA} - {SYSTEM}", brand), P(model["title"], title)] + [P(x, base) for x in model["lines"]] + [Spacer(1, 3 * mm)]
    if model["columns"]:
        width = A4[0] - 28 * mm
        data = [[P(h, head) for h in model["columns"]]] + [[P(c, cell) for c in r] for r in model["rows"]]
        t = LongTable(data, colWidths=[width / len(model["columns"])] * len(model["columns"]), repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), teal), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#DCDCDC")),
                               ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                               ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]))
        story.append(t)
        if not model["rows"]:
            story.append(P(model.get("empty") or "Nothing in this view.", base))
    if model["notes"]:
        story += [Spacer(1, 4 * mm)] + [P(n, small) for n in model["notes"]]
    doc.build(story)
    return buf.getvalue()


def to_xlsx(model):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append([f"{FSA} - {SYSTEM}"])
    ws.append([model["title"]])
    ws["A1"].font = Font(bold=True, color=TEAL)
    ws["A2"].font = Font(bold=True, size=13)
    for x in model["lines"]:
        ws.append([x])
    ws.append([])
    if model["columns"]:
        ws.append(model["columns"])
        hr = ws.max_row
        for c in ws[hr]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=TEAL)
        for r in model["rows"]:
            ws.append(list(r))
        for i, _ in enumerate(model["columns"], start=1):
            ws.column_dimensions[ws.cell(row=hr, column=i).column_letter].width = 26
        for row in ws.iter_rows(min_row=hr + 1):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
    for n in model["notes"]:
        ws.append([n])
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "portrait"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_docx(model):
    from docx import Document
    from docx.shared import Mm, Pt, RGBColor

    d = Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Mm(14))
    p = d.add_paragraph()
    r = p.add_run(f"{FSA} - {SYSTEM}")
    r.bold, r.font.color.rgb = True, RGBColor.from_string(TEAL)
    d.add_heading(model["title"], level=1)
    for x in model["lines"]:
        d.add_paragraph(x)
    if model["columns"]:
        t = d.add_table(rows=1, cols=len(model["columns"]))
        t.style = "Table Grid"
        for i, h in enumerate(model["columns"]):
            t.rows[0].cells[i].text = str(h)
            for run in t.rows[0].cells[i].paragraphs[0].runs:
                run.bold = True
        for row in model["rows"]:
            cells = t.add_row().cells
            for i, c in enumerate(row):
                cells[i].text = str(c)
        for row in t.rows:
            for c in row.cells:
                for para in c.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(8)
    for n in model["notes"]:
        q = d.add_paragraph(n)
        for run in q.runs:
            run.font.size = Pt(8)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def make(model, fmt):
    body = {"pdf": to_pdf, "xlsx": to_xlsx, "docx": to_docx}[fmt](model)
    return body, _name(model, fmt), CONTENT_TYPES[fmt]
