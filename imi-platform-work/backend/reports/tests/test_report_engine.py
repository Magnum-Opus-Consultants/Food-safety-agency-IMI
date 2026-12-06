"""Reporting (Louis Visagie, 28 Nov 2026): the report engine, its scope, its sums and its three files, on daily totals set up directly
(the refresh from the real ledger is tested in test_report_refresh).

Louis's seven tests: 1 one province, last month; 2 the whole country; 3 one week against its seven days; 4 the same report in PDF,
Excel and Word; 5 A4 (the files' page set-up; the print preview is the office page's @media print, A4); 6 an abattoir with no report;
7 a different finding and period. And: nothing is added across species (Louis, 5 Nov 2026)."""
import base64
import datetime
import io
import re
import zlib
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from people.models import Abattoir, Assignment, Person
from reports import jobs
from reports.engine import ReportError, buckets, parse_query, period_bounds, run_report
from reports.exports import did_not_report_line, table_model
from reports.findings import registry, species_code
from reports.models import DayFact, DayReported, ReportJob

OCT = [datetime.date(2026, 10, d) for d in range(1, 32)]
WEEK = [datetime.date(2026, 10, d) for d in range(12, 19)]      # Monday 12 to Sunday 18 October 2026
FLAT = "flat"                                                    # the section with no species (records noting a disease, CARs, ...)


def person(login, roles):
    p = Person.create_with_user(login, f"{login} (invented)", password=None)
    for r, st, sv in roles:
        Assignment.objects.create(person=p, role_id=r, scope_type=st, scope_value=sv)
    return p


def pdf_text(b):
    """The text drawn on the pages of a reportlab PDF (its page streams are ASCII85 + Flate)."""
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", b, re.S):
        data = m.group(1).strip()
        if data.endswith(b"~>"):
            try:
                data = base64.a85decode(data, adobe=True)
            except ValueError:
                pass
        try:
            data = zlib.decompress(data)
        except zlib.error:
            pass
        out.append(data)
    raw = b"\n".join(out)
    texts = re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", raw)
    s = " ".join(t.decode("latin-1") for t in texts)
    s = re.sub(r"\\(.)", r"\1", s)
    return re.sub(r"\s+", " ", s)


def sec(rep, sp=None):
    """A section of the report: by species code, FLAT for the one with no species, or (None) the only section."""
    if sp is None:
        assert len(rep["sections"]) == 1, [s["species"] for s in rep["sections"]]
        return rep["sections"][0]
    want = None if sp == FLAT else sp
    return next(s for s in rep["sections"] if s["species"] == want)


def row(rep, code, sp=None):
    for p in sec(rep, sp)["provinces"]:
        for r in p["abattoirs"]:
            if r["code"] == code:
                return r
    raise AssertionError(f"{code} not in the report")


def prov(rep, name, sp=None):
    return next(p for p in sec(rep, sp)["provinces"] if p["province"] == name)


def codes(rep, i=0):
    return {r["code"] for p in rep["sections"][i]["provinces"] for r in p["abattoirs"]}


class ReportCase(TestCase):
    def setUp(self):
        A = Abattoir.objects.create
        self.gp1 = A(code="GP-1", name="Gauteng one (invented)", species_group="red_meat", province="Gauteng", tier="high")
        self.gp2 = A(code="GP-2", name="Gauteng two (invented)", species_group="red_meat", province="Gauteng", tier="low")
        self.gp3 = A(code="GP-3", name="Gauteng three (invented)", species_group="red_meat", province="Gauteng", tier="low")
        self.fs1 = A(code="FS-1", name="Free State one (invented)", species_group="red_meat", province="Free State", tier="high")
        self.fs2 = A(code="FS-2", name="Free State two (invented)", species_group="red_meat", province="Free State", tier="low")
        self.lp1 = A(code="LP-1", name="Limpopo one (invented)", species_group="red_meat", province="Limpopo", tier="low")
        self.po1 = A(code="PO-1", name="Poultry (invented)", species_group="poultry", province="Gauteng", tier="low")
        self.rm_gp = person("rm-gp", [("rm", "province", "Gauteng")])
        self.arm_fs = person("arm-fs", [("arm", "province", "Free State")])
        self.ho = person("ho-1", [("ho", "national", "")])
        self.imi = person("imi-1", [("imi_manager", "national", "")])
        self.vet = person("vet-1", [("veterinarian", "abattoir", "GP-1")])
        self.insp = person("insp-1", [("inspector", "abattoir", "GP-1")])
        self.bru = registry().resolve("Brucellosis").code
        # GP-1: every day of October; ante-mortem cattle 100 a day, 1 dead on arrival on days 1, 8, 15, 22, 29; Brucellosis noted on
        # 3 and 14 October with C015 case numbers (2 and 3 cattle)
        for d in OCT:
            self.rep(self.gp1, d, "morning", "notifiable", "antemortem")
            self.fact(self.gp1, d, "AM", "Bovine", "inspected", 100)
            self.fact(self.gp1, d, "AM", "Bovine", "lots", 2)
            self.fact(self.gp1, d, "MORNING", "", "opened", 1)
            if d.day in (1, 8, 15, 22, 29):
                self.fact(self.gp1, d, "AM", "Bovine", "doa", 1)
        for d, cases in ((OCT[2], 2), (OCT[13], 3)):
            self.fact(self.gp1, d, self.bru, "", "notified", 1)
            self.fact(self.gp1, d, self.bru, "", "confirmed", 1)
            self.fact(self.gp1, d, self.bru, "Bovine", "case_reports", 1)
            self.fact(self.gp1, d, self.bru, "Bovine", "cases", cases)
        # GP-2: reports on weekdays only, cattle and sheep, never a dead animal in cattle (a real 0); 2 sheep dead on the 14th
        for d in OCT:
            if d.weekday() < 5:
                self.rep(self.gp2, d, "morning", "notifiable", "antemortem")
                self.fact(self.gp2, d, "AM", "Bovine", "inspected", 40)
                self.fact(self.gp2, d, "AM", "Sheep", "inspected", 60)
                if d.day == 14:
                    self.fact(self.gp2, d, "AM", "Sheep", "doa", 2)
        # GP-3: never reports ("no report")
        # FS-1: the second week only, 7 days; FS-2: 12 and 13 October; Brucellosis noted at FS-1 on the 16th WITHOUT case numbers
        for d in WEEK:
            self.rep(self.fs1, d, "morning", "notifiable", "antemortem")
            self.fact(self.fs1, d, "AM", "Bovine", "inspected", 50)
            self.fact(self.fs1, d, "AM", "Bovine", "doa", d.day - 11)       # 1..7
        self.fact(self.fs1, WEEK[4], self.bru, "", "notified", 1)
        self.fact(self.fs1, WEEK[4], self.bru, "", "suspected", 1)
        for d in WEEK[:2]:
            self.rep(self.fs2, d, "morning", "notifiable", "antemortem")
            self.fact(self.fs2, d, "AM", "Bovine", "inspected", 30)
            self.fact(self.fs2, d, "AM", "Bovine", "doa", 10)
        # LP-1 never reports either; PO-1 (poultry, Schedule 9) is never in a red meat (Schedule 8) report

    def fact(self, ab, d, finding, species, measure, value):
        DayFact.objects.create(abattoir=ab, day=d, finding=finding, species=species, measure=measure, value=value)

    def rep(self, ab, d, *sources):
        for s in sources:
            DayReported.objects.create(abattoir=ab, day=d, source=s)

    def report(self, who, **params):
        return run_report(parse_query(params, who))

    def api(self, who, path, **params):
        self.client.force_login(who.user)
        return self.client.get(f"/api/v1/manager/reports/{path}", params)


class LouisTests(ReportCase):
    def test_1_dead_on_arrival_cattle_one_province_last_month(self):
        rep = self.report(self.rm_gp, finding="dead on arrival", species="cattle", area="province", province="Gauteng", period="month", date="2026-10-01")
        self.assertEqual((rep["when"]["from"], rep["when"]["to"]), ("2026-10-01", "2026-10-31"))
        self.assertEqual(row(rep, "GP-1")["values"]["doa"], 5)
        self.assertEqual(row(rep, "GP-1")["values"]["inspected"], 3100)
        self.assertEqual(row(rep, "GP-1")["rate"], "0.16")
        self.assertEqual(row(rep, "GP-2")["values"]["doa"], 0)               # reported, none in cattle: 0
        self.assertEqual(row(rep, "GP-2")["status"], "reported")
        self.assertEqual(row(rep, "GP-2")["days_reported"], 22)
        self.assertIsNone(row(rep, "GP-3")["values"]["doa"])                 # never reported: "no report", not 0
        self.assertEqual(row(rep, "GP-3")["status"], "no_report")
        gp = prov(rep, "Gauteng")
        self.assertEqual(gp["values"]["doa"], 5)
        self.assertEqual((gp["reported"], gp["of"]), (2, 3))                  # the poultry abattoir (Schedule 9) is not counted
        self.assertEqual(rep["reported_line"], "2 of 3 reported")
        self.assertEqual([p["province"] for p in sec(rep)["provinces"]], ["Gauteng"])
        self.assertEqual([d["code"] for d in rep["did_not_report"]], ["GP-3"])
        tiles = {k["key"]: k for k in rep["kpis"]}
        self.assertEqual(tiles["reported"]["value"], "2 of 3")
        self.assertEqual(tiles["main"]["value"], "5")
        self.assertEqual(tiles["rate"]["value"], "0,13 %")                    # the province: 5 per 3 980 cattle inspected
        self.assertEqual(tiles["did_not_report"]["value"], "1")
        self.assertIn("data_updated_at", rep)
        self.assertIn("generated_at", rep)

    def test_2_the_whole_country_adds_up(self):
        rep = self.report(self.ho, finding="AM", measure="doa", species="Bovine", period="month", date="2026-10-20")
        self.assertEqual(rep["where"]["label"], "South Africa")
        s = sec(rep)
        for p in s["provinces"]:
            known = [r["values"]["doa"] for r in p["abattoirs"] if r["values"]["doa"] is not None]
            self.assertEqual(p["values"]["doa"], sum(known) if known else None, p["province"])
        self.assertEqual(s["total"]["values"]["doa"], sum(p["values"]["doa"] or 0 for p in s["provinces"]))
        self.assertEqual(s["total"]["values"]["doa"], 5 + 0 + 28 + 20)
        self.assertEqual(rep["reported_line"], "4 of 6 reported")                  # GP-3 and LP-1 sent nothing
        self.assertEqual({d["code"] for d in rep["did_not_report"]}, {"GP-3", "LP-1"})
        self.assertIsNone(prov(rep, "Limpopo")["values"]["doa"])                     # a province where nobody reported
        self.assertEqual(s["total"]["label"], "South Africa total")

    def test_3_one_week_against_its_seven_days(self):
        week = self.report(self.ho, finding="AM", measure="doa", species="Bovine", period="week", date="2026-10-14", breakdown="day")
        self.assertEqual((week["when"]["from"], week["when"]["to"]), ("2026-10-12", "2026-10-18"))
        days = sec(week)["time"]["rows"]
        self.assertEqual(len(days), 7)
        self.assertTrue(days[0]["label"].startswith("Mon 12 Oct"))
        total = sec(week)["total"]["values"]["doa"]
        self.assertEqual(total, 1 + 28 + 20)
        self.assertEqual(sum(d["values"]["doa"] or 0 for d in days), total)
        self.assertEqual(sec(week)["time"]["total"]["values"]["doa"], total)
        singles = [self.report(self.ho, finding="AM", measure="doa", species="Bovine", period="day", date=d.isoformat()) for d in WEEK]
        self.assertEqual(sum(sec(s)["total"]["values"]["doa"] or 0 for s in singles), total)
        for s, d in zip(singles, days):
            self.assertEqual(sec(s)["total"]["values"]["doa"], d["values"]["doa"])
            self.assertEqual(sec(s)["total"]["reported"], d["reported"])
        for code in ("GP-1", "FS-1", "FS-2"):                                         # per abattoir too
            self.assertEqual(sum(row(s, code)["values"]["doa"] or 0 for s in singles), row(week, code)["values"]["doa"])
        self.assertEqual(row(singles[5], "GP-2")["status"], "no_report")             # Saturday: GP-2 sent nothing
        self.assertEqual(row(week, "GP-2")["days_reported"], 5)

    def test_4_and_5_the_same_report_in_pdf_excel_and_word_on_a4(self):
        from docx import Document
        from openpyxl import load_workbook
        params = dict(finding="AM", measure="doa", species="cattle", area="province", province="Gauteng", period="month", date="2026-10-05",
                      breakdown="week")
        rep = self.report(self.rm_gp, **params)
        model = table_model(rep)["sections"][0]
        files = {}
        for fmt, ctype in (("pdf", "application/pdf"), ("xlsx", "spreadsheetml"), ("docx", "wordprocessingml")):
            res = self.api(self.rm_gp, "export", fmt=fmt, **params)
            self.assertEqual(res.status_code, 200, res.content[:200])
            self.assertIn(ctype, res["Content-Type"])
            self.assertIn(f'.{fmt}"', res["Content-Disposition"])
            self.assertIn("attachment", res["Content-Disposition"])
            files[fmt] = res.content
        needles = ("Food Safety Agency", "2 of 3 reported", "Data last updated", "Report made", "Did not report (1): GP-3")
        # PDF: A4 portrait (595.28 x 841.89 points) on every page, and every cell of both tables on the paper
        b = files["pdf"]
        self.assertTrue(b.startswith(b"%PDF"))
        boxes = re.findall(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", b)
        self.assertTrue(boxes)
        for w, h in boxes:
            self.assertAlmostEqual(float(w), 595.2756, places=1)
            self.assertAlmostEqual(float(h), 841.8898, places=1)
        text = pdf_text(b)
        for needle in needles + ("no report",):
            self.assertIn(needle, text)
        for r in model["rows"] + model["time_rows"]:
            for c in r["cells"]:
                for word in str(c).split():
                    self.assertIn(word, text, f"PDF misses {c!r}")
        # Excel: A4 portrait, fitted to the page width, the same cells (numbers stay numbers)
        wb = load_workbook(io.BytesIO(files["xlsx"]))
        ws = wb["Report"]
        self.assertEqual(int(ws.page_setup.paperSize), 9)
        self.assertEqual(ws.page_setup.orientation, "portrait")
        self.assertEqual(int(ws.page_setup.fitToWidth), 1)
        values = [list(r) for r in ws.iter_rows(values_only=True)]
        flat = [x for r in values for x in r if x is not None]
        self.assertIn("Food Safety Agency - Independent Meat Inspection (IMI)", flat)
        self.assertIn(rep["title"], flat)
        for needle in needles:
            self.assertTrue(any(isinstance(x, str) and needle in x for x in flat), needle)
        start = values.index(next(r for r in values if r[:3] == model["head"][:3]))
        for i, r in enumerate(model["rows"], start=start + 1):
            self.assertEqual(values[i][:len(r["raw"])], r["raw"], f"Excel row {i}")
        gp1 = next(r for r in values if r[1] and str(r[1]).startswith("GP-1"))
        self.assertEqual(gp1[3], 5)
        # Word: A4 portrait (210 x 297 mm), the same cells
        doc = Document(io.BytesIO(files["docx"]))
        s = doc.sections[0]
        self.assertAlmostEqual(s.page_width.mm, 210, delta=0.5)
        self.assertAlmostEqual(s.page_height.mm, 297, delta=0.5)
        body = "\n".join(p.text for p in doc.paragraphs)
        for needle in needles:
            self.assertIn(needle, body)
        place, timet = doc.tables[1], doc.tables[2]
        self.assertEqual([c.text for c in place.rows[0].cells], model["head"])
        for r_, r in zip(place.rows[1:], model["rows"]):
            self.assertEqual([c.text for c in r_.cells], r["cells"])
        for r_, r in zip(timet.rows[1:], model["time_rows"]):
            self.assertEqual([c.text for c in r_.cells], r["cells"])
        self.assertEqual(len(place.rows), len(model["rows"]) + 1)

    def test_6_an_abattoir_with_no_report_is_never_zero(self):
        rep = self.report(self.ho, finding="AM", measure="inspected", period="day", date="2026-10-17")      # a Saturday
        self.assertEqual([s["species"] for s in rep["sections"]], ["Bovine"])        # only cattle that day
        self.assertEqual(row(rep, "GP-2")["status"], "no_report")
        self.assertTrue(all(v is None for v in row(rep, "GP-2")["values"].values()))
        self.assertEqual(row(rep, "GP-1")["values"]["inspected"], 100)
        rows = table_model(rep)["sections"][0]["rows"]
        gp2 = next(r for r in rows if r.get("code") == "GP-2")
        self.assertEqual(gp2["cells"][2:], ["no report"] * (len(gp2["cells"]) - 2))
        self.assertNotIn("0", gp2["cells"])
        self.assertIsNone(prov(rep, "Limpopo")["values"]["inspected"])              # nobody in the province reported: "no report", not 0
        self.assertIn("GP-2", did_not_report_line(rep))
        self.assertEqual({d["code"] for d in rep["did_not_report"]}, {"GP-2", "GP-3", "FS-2", "LP-1"})

    def test_7_a_different_disease_and_period(self):
        rep = self.report(self.ho, finding="Brucellosis", period="quarter", date="2026-11-02")
        self.assertEqual((rep["when"]["from"], rep["when"]["to"]), ("2026-10-01", "2026-12-31"))
        self.assertEqual([s["species"] for s in rep["sections"]], [None, "Bovine", "Sheep"])   # never added across species
        self.assertEqual(row(rep, "GP-1", "Bovine")["values"]["cases"], 5)
        self.assertEqual(row(rep, "GP-1", FLAT)["values"]["notified"], 2)
        self.assertEqual(row(rep, "GP-1", FLAT)["values"]["confirmed"], 2)
        self.assertEqual(row(rep, "GP-2", "Bovine")["values"]["cases"], 0)          # answered the question every day: no disease = 0
        self.assertEqual(row(rep, "GP-1", "Sheep")["values"]["cases"], 0)
        fs1 = row(rep, "FS-1", "Bovine")
        self.assertIsNone(fs1["values"]["cases"])                                    # noted, but no C015 numbers: "not given", not 0
        self.assertEqual(fs1["not_given"], ["cases"])
        self.assertEqual(row(rep, "FS-1", FLAT)["values"]["notified"], 1)
        self.assertEqual(sec(rep, "Bovine")["total"]["values"]["cases"], 5)
        self.assertTrue(any("not given" in n for n in rep["notes"]))
        cattle = self.report(self.ho, finding="brucellosis", species="Bovine", period="year", date="2026-10-02")
        self.assertEqual(cattle["when"]["label"], "The year 2026")
        self.assertEqual(row(cattle, "GP-1")["rate"], "0.16")                       # 5 cases per 3 100 cattle inspected

    def test_nothing_is_added_across_species(self):
        rep = self.report(self.ho, finding="AM", measure="inspected", period="month", date="2026-10-01")
        self.assertTrue(rep["split_by_species"])
        self.assertEqual([s["species"] for s in rep["sections"]], ["Bovine", "Sheep"])
        self.assertEqual(row(rep, "GP-2", "Bovine")["values"]["inspected"], 22 * 40)
        self.assertEqual(row(rep, "GP-2", "Sheep")["values"]["inspected"], 22 * 60)
        self.assertEqual(sec(rep, "Bovine")["total"]["values"]["inspected"], 3100 + 880 + 350 + 60)
        self.assertEqual(sec(rep, "Sheep")["total"]["values"]["inspected"], 1320)
        main = next(k for k in rep["kpis"] if k["key"] == "main")
        self.assertIn("Not added together", main["sub"])
        self.assertTrue(any("Nothing is added across species" in n for n in rep["notes"]))
        for m in table_model(rep)["sections"]:
            self.assertTrue(m["label"])                                               # each table says which species it is

    def test_a_report_on_an_old_form_name_whose_type_was_not_recorded(self):
        code = "UNDECIDED:swine-fever"
        self.fact(self.gp1, OCT[4], code, "", "notified", 1)
        self.fact(self.gp1, OCT[4], code, "", "suspected", 1)
        rep = self.report(self.ho, finding=code, measure="notified", period="month", date="2026-10-01")
        self.assertEqual(rep["what"]["finding"]["name"], "Swine fever (type not recorded)")
        self.assertEqual(row(rep, "GP-1", FLAT)["values"]["notified"], 1)
        self.assertEqual(row(rep, "GP-2", FLAT)["values"]["notified"], 0)
        opt = self.api(self.ho, "options").json()                   # offered on its own line, as seen in the data
        self.assertTrue(any(i["finding"] == code and i["label"] == "Swine fever (type not recorded)" for g in opt["topics"] for i in g["items"]))

    def test_measles_with_no_production_recorded_every_abattoir_shows_no_report(self):
        """Before the Production build post-mortem had no data source at all. Since it (spec 29 Nov 2026) condemnations come from
        Production; this set-up holds no Production day, so every abattoir still shows 'no report' (never 0) and the note says why."""
        rep = self.report(self.ho, finding="measles", species="cattle", period="month", date="2026-10-01")
        self.assertIn("Cysticercus bovis", rep["what"]["finding"]["name"])
        self.assertTrue(rep["what"]["has_source"])
        self.assertEqual(rep["reported"], 0)
        self.assertTrue(all(r["status"] == "no_report" for p in sec(rep)["provinces"] for r in p["abattoirs"]))
        self.assertIsNone(sec(rep)["total"]["values"]["condemned"])
        self.assertTrue(any("sent no Production record" in n for n in rep["notes"]), rep["notes"])
        self.assertEqual(len(rep["did_not_report"]), 6)


class ScopeTests(ReportCase):
    def test_a_regional_manager_sees_his_province_only(self):
        rep = self.report(self.rm_gp, finding="AM", measure="inspected", period="month", date="2026-10-01")
        for i in range(len(rep["sections"])):
            self.assertEqual(codes(rep, i), {"GP-1", "GP-2", "GP-3"})
        self.assertTrue(rep["where"]["label"].startswith("Your"))
        with self.assertRaises(ReportError) as e:
            parse_query({"finding": "AM", "area": "province", "province": "Free State"}, self.rm_gp)
        self.assertEqual(e.exception.status, 403)
        with self.assertRaises(ReportError) as e:
            parse_query({"finding": "AM", "area": "abattoir", "abattoir": "FS-1"}, self.rm_gp)
        self.assertEqual(e.exception.status, 403)
        with self.assertRaises(ReportError) as e:
            parse_query({"finding": "AM", "area": "abattoir", "abattoir": "NOPE-9"}, self.rm_gp)
        self.assertEqual(e.exception.status, 404)

    def test_head_office_and_the_imi_manager_see_the_country(self):
        for who in (self.ho, self.imi):
            rep = self.report(who, finding="NC", period="month", date="2026-10-01")
            self.assertEqual(sec(rep)["total"]["of"], 6)
            self.assertEqual(rep["where"]["label"], "South Africa")

    def test_a_vet_sees_his_abattoirs_and_an_assistant_rm_his_province(self):
        rep = self.report(self.vet, finding="AM", period="month", date="2026-10-01")
        self.assertEqual(codes(rep), {"GP-1"})
        rep = self.report(self.arm_fs, finding="AM", period="month", date="2026-10-01")
        self.assertEqual(codes(rep), {"FS-1", "FS-2"})

    def test_the_routes(self):
        self.assertEqual(self.api(self.insp, "run", finding="AM").status_code, 403)          # an inspector holds no report.read
        self.assertEqual(self.api(self.insp, "options").status_code, 403)
        self.client.logout()
        self.assertIn(self.client.get("/api/v1/manager/reports/run?finding=AM").status_code, (401, 403))
        r = self.api(self.rm_gp, "run", finding="AM", area="province", province="Free State")
        self.assertEqual(r.status_code, 403)
        r = self.api(self.rm_gp, "export", fmt="pdf", finding="AM", area="province", province="Free State")
        self.assertEqual(r.status_code, 403)
        opt = self.api(self.rm_gp, "options").json()
        self.assertEqual(opt["provinces"], ["Gauteng"])
        self.assertEqual({a["code"] for a in opt["abattoirs"]}, {"GP-1", "GP-2", "GP-3", "PO-1"})
        self.assertTrue(any("disease" in g["label"].lower() for g in opt["topics"]))
        r = self.api(self.rm_gp, "run", finding="AM", period="week", date="2026-10-14")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["reported_line"], "2 of 3 reported")


class InputTests(ReportCase):
    def test_bad_inputs_are_refused_plainly(self):
        cases = [({"finding": ""}, 400), ({"finding": "no such thing"}, 404), ({"finding": "AM", "measure": "cases"}, 400),
                 ({"finding": "AM", "period": "fortnight"}, 400), ({"finding": "AM", "period": "range", "from": "2026-10-10", "to": "2026-10-01"}, 400),
                 ({"finding": "AM", "period": "range", "from": "2020-01-01", "to": "2026-01-01"}, 400), ({"finding": "AM", "species": "unicorn"}, 400),
                 ({"finding": "AM", "date": "31/10/2026"}, 400), ({"finding": "AM", "area": "planet"}, 400)]
        for params, status in cases:
            with self.subTest(params=params):
                r = self.api(self.ho, "run", **params)
                self.assertEqual(r.status_code, status, r.content[:200])
                self.assertIn("detail", r.json())
        self.assertEqual(self.api(self.ho, "export", fmt="csv", finding="AM").status_code, 400)

    def test_an_ambiguous_old_form_name_is_its_own_line_and_never_guessed(self):
        """The old forms' placeholder 'Swine Fever' is African OR classical swine fever (official list: matching.legacy_names). It used to
        fall through to the single word 'fever' and become the condemnation C-FEVER."""
        from reports.findings import Finding, Registry
        reg = Registry([Finding("D-ASF", "African swine fever", "disease", ["ASF"], ["Pig"], official=True),
                        Finding("D-CSF", "Classical swine fever", "disease", ["CSF", "Hog cholera"], ["Pig"], official=True),
                        Finding("C-FEVER", "Fever", "condemnation", ["Pyrexia"], [], official=True),
                        Finding("D-LSD", "Lumpy skin disease", "disease", ["LSD"], ["Bovine"], official=True)],
                       "official", "test", legacy={"swine fever": ["D-ASF", "D-CSF"], "lumpy skin disease": ["D-LSD"]})
        for typed in ("Swine Fever", "swine fever", "Swine fever (suspected)", "suspected swine fever", "SWINE FEVER in pigs"):
            f = reg.resolve_or_unlisted(typed)
            self.assertEqual(f.code, "UNDECIDED:swine-fever", typed)
            self.assertEqual(f.name, "Swine fever (type not recorded)")
            self.assertIn("African swine fever or Classical swine fever", f.note)
        self.assertEqual(reg.resolve("UNDECIDED:swine-fever").name, "Swine fever (type not recorded)")
        self.assertEqual(reg.resolve_or_unlisted("Fever").code, "C-FEVER")                      # the word alone is that entry
        self.assertTrue(reg.resolve_or_unlisted("fever of unknown cause").code.startswith("UNLISTED:"))   # never a guess
        self.assertEqual(reg.resolve_or_unlisted("Lumpy Skin Disease").code, "D-LSD")
        self.assertEqual(reg.resolve_or_unlisted("suspected lumpy skin disease in cattle").code, "D-LSD")
        self.assertEqual(reg.resolve_or_unlisted("hog cholera").code, "D-CSF")
        real = registry()
        if real.source == "official":                                                           # and the real list
            self.assertEqual(real.resolve_or_unlisted("Swine Fever").code, "UNDECIDED:swine-fever")
            self.assertEqual(real.resolve_or_unlisted("Swine fever (suspected)").code, "UNDECIDED:swine-fever")

    def test_periods(self):
        d = datetime.date(2026, 10, 14)
        self.assertEqual(period_bounds("day", d)[:2], (d, d))
        self.assertEqual(period_bounds("week", d)[:2], (datetime.date(2026, 10, 12), datetime.date(2026, 10, 18)))
        self.assertEqual(period_bounds("month", d)[:2], (datetime.date(2026, 10, 1), datetime.date(2026, 10, 31)))
        self.assertEqual(period_bounds("quarter", d)[:2], (datetime.date(2026, 10, 1), datetime.date(2026, 12, 31)))
        self.assertEqual(period_bounds("year", d)[:2], (datetime.date(2026, 1, 1), datetime.date(2026, 12, 31)))
        self.assertEqual(period_bounds("month", datetime.date(2028, 2, 10))[1], datetime.date(2028, 2, 29))
        self.assertEqual(len(buckets(datetime.date(2026, 10, 1), datetime.date(2026, 10, 31), "week")), 5)
        months = buckets(datetime.date(2026, 10, 15), datetime.date(2026, 12, 5), "month")
        self.assertEqual([(a.isoformat(), b.isoformat()) for a, b, _ in months],
                         [("2026-10-15", "2026-10-31"), ("2026-11-01", "2026-11-30"), ("2026-12-01", "2026-12-05")])

    def test_synonyms_resolve_to_one_official_entry(self):
        reg = registry()
        self.assertIn("bovis", reg.resolve("measles", "Bovine").name.lower())
        self.assertIn("cellulosae", reg.resolve("measles", "Pig").name.lower())
        self.assertIn("ovis", reg.resolve("Measles", "Sheep").name.lower())
        self.assertEqual(reg.resolve("Cysticercus bovis").code, reg.resolve("beef measles").code)
        self.assertEqual(reg.resolve("LSD").code, reg.resolve("Lumpy Skin Disease").code)
        self.assertEqual(reg.resolve_or_unlisted("suspected lumpy skin disease").code, reg.resolve("lumpy skin disease").code)
        self.assertTrue(reg.resolve_or_unlisted("Zebra pox").code.startswith("UNLISTED:"))
        self.assertIsNone(reg.resolve("cars", listed_only=True))                        # a typed disease never becomes "NC"
        if reg.source == "official":                                                    # the official list's legacy names
            self.assertTrue(reg.resolve_or_unlisted("Swine Fever").code.startswith("UNDECIDED:"))   # African OR classical: a person decides
            self.assertEqual(reg.resolve_or_unlisted("Tuberculosis").code, reg.resolve("TB").code)
        self.assertEqual(species_code("cattle"), "Bovine")
        self.assertEqual(species_code("Lambs"), "Sheep")
        self.assertEqual(species_code(""), "")
        self.assertEqual(species_code("ostrich"), "Other")


class BackgroundTests(ReportCase):
    def test_a_large_report_is_made_in_the_background_for_the_person_who_asked(self):
        with mock.patch("reports.engine.SYNC_LIMIT", 10):
            r = self.api(self.ho, "run", finding="AM", measure="doa", period="year", date="2026-10-01")
            self.assertEqual(r.status_code, 202)
            job = r.json()["job_id"]
            self.assertEqual(r.json()["status"], "queued")
            x = self.api(self.ho, "export", fmt="docx", finding="AM", measure="doa", period="year", date="2026-10-01")
            self.assertEqual(x.status_code, 202)
            fjob = x.json()["job_id"]
        self.assertEqual(self.api(self.ho, f"jobs/{fjob}/file").status_code, 409)       # not made yet
        self.assertEqual(jobs.process(), 2)                                             # the worker (a separate process)
        got = self.api(self.ho, f"jobs/{job}").json()
        self.assertEqual(got["status"], "done")
        totals = {s["species"]: s["total"]["values"]["doa"] for s in got["result"]["sections"]}
        self.assertEqual(totals, {"Bovine": 5 + 28 + 20, "Sheep": 2})                   # per species, never added together
        f = self.api(self.ho, f"jobs/{fjob}/file")
        self.assertEqual(f.status_code, 200)
        self.assertIn("wordprocessingml", f["Content-Type"])
        self.assertEqual(self.api(self.imi, f"jobs/{job}").status_code, 404)           # another person's job: not found
        self.assertEqual(self.api(self.imi, f"jobs/{fjob}/file").status_code, 404)
        self.assertEqual(self.api(self.ho, "jobs/not-a-uuid").status_code, 404)

    def test_a_job_is_run_with_the_scope_the_person_has_when_it_runs(self):
        q = parse_query({"finding": "AM", "period": "month", "date": "2026-10-01"}, self.rm_gp)
        job = jobs.create(self.rm_gp, q, "json")
        Assignment.objects.filter(person=self.rm_gp).update(valid_to=timezone.localdate() - datetime.timedelta(days=1))
        Assignment.objects.create(person=self.rm_gp, role_id="rm", scope_type="province", scope_value="Free State")
        jobs.process()
        job.refresh_from_db()
        self.assertEqual({r["code"] for p in job.result["sections"][0]["provinces"] for r in p["abattoirs"]}, {"FS-1", "FS-2"})
        self.assertEqual(ReportJob.objects.filter(status="done").count(), 1)
