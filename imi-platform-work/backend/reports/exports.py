"""The same report as PDF, Excel and Word: ALWAYS A4 (portrait), the same content from one table model (table_model), with the FSA
name, the report title, the filters, "X of Y abattoirs reported", when the data was last updated and when the report was made.

Libraries (pure pip wheels on Ubuntu 24.04 / Python 3.12, no system packages): reportlab (PDF), openpyxl (Excel), python-docx (Word).
"""
import io
import re
from xml.sax.saxutils import escape

from .engine import NO_REPORT, NOT_GIVEN

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
TEAL, TEAL_SOFT, CHIP, MUTED = "007890", "E9F4F6", "F2F2F2", "6D6D6D"
A4_MM = (210, 297)


def num_text(v):
    """1234567 -> '1 234 567' (South African style: a space between thousands)."""
    return f"{v:,}".replace(",", " ")


def when_text(iso):
    if not iso:
        return "not yet"
    return f"{iso[:10]} {iso[11:16]}"


def cell_text(v, not_given=False):
    if v is None:
        return NOT_GIVEN if not_given else NO_REPORT
    return num_text(v) if isinstance(v, int) else str(v)


def status_lines(rep):
    return [rep["reported_line"] + f" ({rep['days_line']})",
            f"Data last updated: {when_text(rep.get('data_updated_at'))}"
            + (f" (includes everything received up to {when_text(rep['newest_data_at'])})" if rep.get("newest_data_at") else ""),
            f"Report made: {when_text(rep.get('generated_at'))}" + (f" by {rep['generated_by']}" if rep.get("generated_by") else "")]


def summary_line(rep):
    """The tiles of the screen in one line (paper has no tiles)."""
    return " - ".join(f"{k['label']}: {k['value']}" for k in rep.get("kpis", []))


def did_not_report_line(rep):
    d = rep.get("did_not_report") or []
    if not d:
        return "Did not report: every expected abattoir reported."
    return f"Did not report ({len(d)}): " + "; ".join(f"{x['code']} {x['name']} ({x['province']})" for x in d)


def table_model(rep):
    """Every section (one per species when 'All species': nothing is added across species) as rows of cells. Each row: kind (abattoir |
    province | total | time), the text of every cell (what PDF and Word print) and the raw values (what Excel stores: numbers stay
    numbers). One model, so the three files agree."""
    sections = [section_model(rep, sec) for sec in rep["sections"]]
    return {"sections": sections, "ncols": max(s["ncols"] for s in sections)}


def section_model(rep, sec):
    cols = sec["columns"]
    by_ab = rep["detail"] == "abattoirs"
    head = (["Province", "Abattoir", "Days reported"] if by_ab else ["Province", "Abattoirs reported", "Days reported"]) + [c["label"] for c in cols]

    def number_cells(r):
        texts, raws = [], []
        for c in cols:
            if c["key"] in ("rate", "rate2"):                # the '%' columns (a condemnation report has two: carcasses, offal)
                v = r.get(c["key"])
                texts.append(v.replace(".", ",") if v is not None else "-")     # printed with the design's decimal comma (Excel keeps a number)
                raws.append(float(v) if v is not None else "-")
            else:
                v = r["values"].get(c["key"])
                ng = c["key"] in (r.get("not_given") or [])
                texts.append(cell_text(v, ng))
                raws.append(v if v is not None else (NOT_GIVEN if ng else NO_REPORT))
        return texts, raws

    rows = []
    for p in sec["provinces"]:
        if by_ab:
            for a in p["abattoirs"]:
                t, raw = number_cells(a)
                days = f"{a['days_reported']} of {a['days_possible']}" if a["status"] == "reported" else NO_REPORT
                lead = [a["province"], f"{a['code']} {a['name']}", days]
                rows.append({"kind": "abattoir", "status": a["status"], "cells": lead + t, "raw": lead + raw, "code": a["code"]})
        t, raw = number_cells(p)
        lead = [p["province"], f"Total: {p['reported']} of {p['of']} expected reported", f"{p['days_reported']} of {p['days_possible']}"]
        rows.append({"kind": "province", "status": "reported" if p["reported"] else "no_report", "cells": lead + t, "raw": lead + raw})
    tot = sec["total"]
    t, raw = number_cells(tot)
    lead = [tot["label"], f"Total: {tot['reported']} of {tot['of']} reported", f"{tot['days_reported']} of {tot['days_possible']}"]
    rows.append({"kind": "total", "status": "reported" if tot["reported"] else "no_report", "cells": lead + t, "raw": lead + raw})

    time_head, time_rows = None, []
    if sec.get("time"):
        tt = sec["time"]
        time_head = [{"day": "Day", "week": "Week", "month": "Month"}.get(tt["unit"], "Period"), "Abattoirs reported"] + [c["label"] for c in cols]
        for r in tt["rows"]:
            t, raw = number_cells(r)
            lead = [r["label"], "not yet (future)" if r["future"] else f"{r['reported']} of {r['of']}"]
            time_rows.append({"kind": "time", "status": "reported" if r["reported"] else "no_report", "cells": lead + t, "raw": lead + raw})
        t, raw = number_cells(tt["total"])
        lead = [tt["total"]["label"], f"{tt['total']['reported']} of {tt['total']['of']}"]
        time_rows.append({"kind": "total", "status": "reported", "cells": lead + t, "raw": lead + raw})
    return {"label": sec.get("label") or "", "head": head, "rows": rows, "time_head": time_head, "time_rows": time_rows, "ncols": len(head),
            "unit": (sec.get("time") or {}).get("unit")}


def filename(rep, ext):
    p = rep["params"]
    parts = ["IMI-report", p.get("finding", ""), p.get("measure", ""), p.get("species", "") or "all-species",
             p.get("province") or p.get("abattoir") or "country", rep["when"]["from"], rep["when"]["to"]]
    base = "_".join(re.sub(r"[^A-Za-z0-9-]+", "-", str(x)).strip("-") for x in parts if x)
    return f"{base[:150]}.{ext}"


# ---------------- PDF (reportlab) ----------------
def to_pdf(rep):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    model = table_model(rep)
    teal, soft, chip, muted = (colors.HexColor("#" + c) for c in (TEAL, TEAL_SOFT, CHIP, MUTED))
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=8.5, leading=10.5)
    small = ParagraphStyle("s", parent=base, fontSize=7.5, leading=9.5, textColor=muted)
    cellp = ParagraphStyle("c", parent=base, fontSize=7.5, leading=9)
    cellb = ParagraphStyle("cb", parent=cellp, fontName="Helvetica-Bold")
    headp = ParagraphStyle("h", parent=cellp, fontName="Helvetica-Bold", textColor=colors.white)
    num = ParagraphStyle("n", parent=cellp, alignment=TA_RIGHT)
    numb = ParagraphStyle("nb", parent=num, fontName="Helvetica-Bold")
    numh = ParagraphStyle("nh", parent=headp, alignment=TA_RIGHT)
    gone = ParagraphStyle("g", parent=num, fontName="Helvetica-Oblique", textColor=muted)
    brand = ParagraphStyle("br", parent=base, fontName="Helvetica-Bold", fontSize=10, textColor=teal)
    title = ParagraphStyle("t", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=16, spaceBefore=2, spaceAfter=4)
    width = A4[0] - 28 * mm

    def P(text, style):
        return Paragraph(escape(str(text)), style)

    def widths(n_lead, n):
        lead = [26 * mm, 50 * mm, 20 * mm][:n_lead] if n_lead == 3 else [46 * mm, 24 * mm]
        rest = (width - sum(lead)) / max(1, n - n_lead)
        return lead + [rest] * (n - n_lead)

    def build_table(head, rows, n_lead):
        data = [[P(h, headp if i < n_lead else numh) for i, h in enumerate(head)]]
        style = [("BACKGROUND", (0, 0), (-1, 0), teal), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                 ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#DCDCDC")),
                 ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                 ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
        for i, r in enumerate(rows, start=1):
            strong = r["kind"] in ("province", "total")
            line = []
            for j, c in enumerate(r["cells"]):
                if j < n_lead:
                    line.append(P(c, cellb if strong else cellp))
                elif c in (NO_REPORT, NOT_GIVEN):
                    line.append(P(c, gone))
                else:
                    line.append(P(c, numb if strong else num))
            data.append(line)
            if r["kind"] == "province":
                style.append(("BACKGROUND", (0, i), (-1, i), chip))
            elif r["kind"] == "total":
                style.append(("BACKGROUND", (0, i), (-1, i), soft))
                style.append(("LINEABOVE", (0, i), (-1, i), 0.8, teal))
        t = LongTable(data, colWidths=widths(n_lead, len(head)), repeatRows=1)
        t.setStyle(TableStyle(style))
        return t

    footer = f"{rep['fsa']} - {rep['system']} - {rep['title']}"
    made = f"Report made {when_text(rep.get('generated_at'))}"

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            n = len(self._pages)
            for st in self._pages:
                self.__dict__.update(st)
                self.setFont("Helvetica", 7)
                self.setFillColor(muted)
                self.drawString(14 * mm, 9 * mm, footer[:120])
                self.drawRightString(A4[0] - 14 * mm, 9 * mm, f"{made} - Page {self._pageNumber} of {n}")
                super().showPage()
            super().save()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=13 * mm, bottomMargin=16 * mm,
                            title=rep["title"], author=rep["fsa"], subject="IMI report", creator="IMI platform")
    story = [P(f"{rep['fsa']} - {rep['system']}", brand), P(rep["title"], title)]
    ft = Table([[P(k, cellb), P(v, cellp)] for k, v in rep["filters"]], colWidths=[24 * mm, width - 24 * mm], hAlign="LEFT")
    ft.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 0.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [ft, Spacer(1, 3 * mm)]
    lines = status_lines(rep)
    story += [Paragraph(f"<b>{escape(lines[0])}</b>", base), P(summary_line(rep), base), P(lines[1], small), P(lines[2], small),
              Spacer(1, 3 * mm)]
    secp = ParagraphStyle("sec", parent=base, fontName="Helvetica-Bold", fontSize=10, textColor=teal, spaceBefore=2)
    for i, sm in enumerate(model["sections"]):
        if i:
            story.append(Spacer(1, 5 * mm))
        if sm["label"]:
            story += [P(sm["label"], secp), Spacer(1, 1.5 * mm)]
        story.append(build_table(sm["head"], sm["rows"], 3))
        if sm["time_head"]:
            story += [Spacer(1, 4 * mm), P("By " + sm["unit"] + " (the rows add up to the total of the period)", cellb), Spacer(1, 1.5 * mm),
                      build_table(sm["time_head"], sm["time_rows"], 2)]
    story += [Spacer(1, 4 * mm), P(did_not_report_line(rep), base)]
    if rep["notes"]:
        story += [Spacer(1, 4 * mm), P("Notes", cellb)] + [P("- " + n, small) for n in rep["notes"]]
    doc.build(story, canvasmaker=NumberedCanvas)
    return buf.getvalue()


# ---------------- Excel (openpyxl) ----------------
def to_xlsx(rep):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    model = table_model(rep)
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    head_fill, prov_fill, tot_fill = (PatternFill("solid", fgColor=c) for c in (TEAL, CHIP, TEAL_SOFT))
    thin = Side(style="thin", color="DCDCDC")
    ws.append([f"{rep['fsa']} - {rep['system']}"])
    ws["A1"].font = Font(bold=True, color=TEAL, size=11)
    ws.append([rep["title"]])
    ws["A2"].font = Font(bold=True, size=13)
    for k, v in rep["filters"]:
        ws.append([k, v])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
    ws.append([])
    lines = status_lines(rep)
    for i, line in enumerate([lines[0], summary_line(rep)] + lines[1:]):
        ws.append([line])
        ws.cell(ws.max_row, 1).font = Font(bold=(i == 0), color=None if i < 2 else MUTED)
    ws.append([])

    def write_table(head, rows, n_lead):
        ws.append(head)
        hr = ws.max_row
        for j in range(1, len(head) + 1):
            c = ws.cell(hr, j)
            c.font, c.fill = Font(bold=True, color="FFFFFF"), head_fill
            c.alignment = Alignment(wrap_text=True, vertical="top", horizontal="left" if j <= n_lead else "right")
        for r in rows:
            ws.append(r["raw"])
            rr = ws.max_row
            for j in range(1, len(head) + 1):
                c = ws.cell(rr, j)
                c.border = Border(bottom=thin)
                if j > n_lead:
                    c.alignment = Alignment(horizontal="right")
                    if isinstance(c.value, float):
                        c.number_format = "0.00"
                    elif isinstance(c.value, int):
                        c.number_format = "#,##0"
                    elif c.value in (NO_REPORT, NOT_GIVEN):
                        c.font = Font(italic=True, color=MUTED)
                if r["kind"] in ("province", "total"):
                    c.font = Font(bold=True, italic=c.font.italic, color=c.font.color)
                    c.fill = prov_fill if r["kind"] == "province" else tot_fill
        return hr

    header_rows = []
    for i, sm in enumerate(model["sections"]):
        if i:
            ws.append([])
        if sm["label"]:
            ws.append([sm["label"]])
            ws.cell(ws.max_row, 1).font = Font(bold=True, color=TEAL, size=11)
        header_rows.append(write_table(sm["head"], sm["rows"], 3))
        if sm["time_head"]:
            ws.append([])
            ws.append([f"By {sm['unit']} (the rows add up to the total of the period)"])
            ws.cell(ws.max_row, 1).font = Font(bold=True)
            write_table(sm["time_head"], sm["time_rows"], 2)
    header_row = header_rows[0]
    ws.append([])
    ws.append([did_not_report_line(rep)])
    ws.cell(ws.max_row, 1).font = Font(bold=True)
    if rep["notes"]:
        ws.append([])
        ws.append(["Notes"])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
        for n in rep["notes"]:
            ws.append([n])
            ws.cell(ws.max_row, 1).font = Font(color=MUTED, size=9)
    for j, w in enumerate([22, 38, 15] + [16] * (model["ncols"] - 3), start=1):
        ws.column_dimensions[get_column_letter(j)].width = w
    if len(header_rows) == 1:                       # one table: its header row stays in view and is printed on every page
        ws.freeze_panes = ws.cell(header_row + 1, 1)
        ws.print_title_rows = f"{header_row}:{header_row}"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = ws.ORIENTATION_PORTRAIT
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.55
    ws.page_margins.top, ws.page_margins.bottom = 0.6, 0.7
    ws.oddHeader.left.text = f"{rep['fsa']} - IMI"
    ws.oddHeader.right.text = "Report made " + when_text(rep.get("generated_at"))
    ws.oddFooter.left.text = rep["title"][:200]
    ws.oddFooter.right.text = "Page &P of &N"
    wb.properties.title = rep["title"][:250]
    wb.properties.creator = rep["fsa"]
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------- Word (python-docx) ----------------
def to_docx(rep):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    model = table_model(rep)
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.PORTRAIT
    sec.page_width, sec.page_height = Mm(A4_MM[0]), Mm(A4_MM[1])
    sec.left_margin = sec.right_margin = Mm(14)
    sec.top_margin, sec.bottom_margin = Mm(13), Mm(15)
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(8.5)
    teal, muted = RGBColor.from_string(TEAL), RGBColor.from_string(MUTED)

    def para(text, size=8.5, bold=False, color=None, after=2):
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.font.size, r.font.bold = Pt(size), bold
        if color is not None:
            r.font.color.rgb = color
        p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.space_before = Pt(0)
        return p

    def put(cell, text, size=7.5, bold=False):
        p = cell.paragraphs[0]
        for r in list(p.runs):
            r._r.getparent().remove(r._r)
        run = p.add_run(str(text))
        run.font.size, run.font.bold = Pt(size), bold
        return run

    def shade(cell, fill):
        tc = cell._tc.get_or_add_tcPr()
        sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear")
        sh.set(qn("w:color"), "auto")
        sh.set(qn("w:fill"), fill)
        tc.append(sh)

    para(f"{rep['fsa']} - {rep['system']}", 10, True, teal)
    para(rep["title"], 13, True, after=4)
    ft = doc.add_table(rows=0, cols=2)
    for k, v in rep["filters"]:
        cells = ft.add_row().cells
        put(cells[0], k, 8.5, True)
        put(cells[1], v, 8.5)
        cells[0].width, cells[1].width = Mm(26), Mm(156)
    lines = status_lines(rep)
    para("", after=0)
    para(lines[0], 9, True)
    para(summary_line(rep), 8.5, after=1)
    para(lines[1], 7.5, color=muted, after=0)
    para(lines[2], 7.5, color=muted, after=4)

    def write_table(head, rows, n_lead):
        t = doc.add_table(rows=1, cols=len(head))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        tr = t.rows[0]._tr.get_or_add_trPr()
        th = OxmlElement("w:tblHeader")             # the header row is repeated on every page
        th.set(qn("w:val"), "true")
        tr.append(th)
        for j, h in enumerate(head):
            c = t.rows[0].cells[j]
            run = put(c, h, 7.5, True)
            run.font.color.rgb = RGBColor(255, 255, 255)
            if j >= n_lead:
                c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            shade(c, TEAL)
        for r in rows:
            cells = t.add_row().cells
            strong = r["kind"] in ("province", "total")
            for j, text in enumerate(r["cells"]):
                run = put(cells[j], text, 7.5, strong)
                if j >= n_lead:
                    cells[j].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    if text in (NO_REPORT, NOT_GIVEN):
                        run.font.italic, run.font.color.rgb = True, muted
                if r["kind"] == "province":
                    shade(cells[j], CHIP)
                elif r["kind"] == "total":
                    shade(cells[j], TEAL_SOFT)
        return t

    for i, sm in enumerate(model["sections"]):
        if i:
            para("", after=0)
        if sm["label"]:
            para(sm["label"], 10, True, teal, after=2)
        write_table(sm["head"], sm["rows"], 3)
        if sm["time_head"]:
            para("", after=0)
            para(f"By {sm['unit']} (the rows add up to the total of the period)", 9, True)
            write_table(sm["time_head"], sm["time_rows"], 2)
    para("", after=0)
    para(did_not_report_line(rep), 8.5, True)
    if rep["notes"]:
        para("", after=0)
        para("Notes", 9, True)
        for n in rep["notes"]:
            para("- " + n, 7.5, color=muted, after=1)
    fp = sec.footer.paragraphs[0]
    fp.text = f"{rep['fsa']} - IMI - report made {when_text(rep.get('generated_at'))} - page "
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    fp._p.append(fld)
    for run in fp.runs:
        run.font.size = Pt(7)
    doc.core_properties.title = rep["title"][:250]
    doc.core_properties.author = rep["fsa"]
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


MAKERS = {"pdf": to_pdf, "xlsx": to_xlsx, "docx": to_docx}


def make(rep, fmt):
    return MAKERS[fmt](rep), filename(rep, fmt), CONTENT_TYPES[fmt]
