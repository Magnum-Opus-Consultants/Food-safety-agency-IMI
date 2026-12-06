"""Production build (spec "Production build spec (29 Nov 2026)"): the head counts (animals slaughtered per species) and the whole-carcass
and offal condemnations by condition become daily totals, so "condemnations by condition, province, abattoir, period" works. Made from
the REAL ledger (messages through POST /api/v1/sync), refreshed and rebuilt like the other totals. Invented data only."""
import io

from django.core.management import call_command

from ledger.tests.helpers import now_sa, prod_msg, results, sync
from ledger.tests.test_decisions import MorningCase
from people.models import Assignment, Person
from reports.findings import registry
from reports.models import DayFact, DayReported
from reports.refresh import refresh

CATTLE = {"line": 1, "species": "Cattle"}


class ProductionReportTests(MorningCase):
    def setUp(self):
        super().setUp()
        self.decide("may")
        self.day = now_sa().date()
        self.ho = Person.create_with_user("ho-p", "ho-p (invented)", password=None)
        Assignment.objects.create(person=self.ho, role_id="ho", scope_type="national", scope_value="")

    def p(self, key, slot, data):
        r = results(sync(self, self.insp1, self.dev1, [prod_msg(self, self.rid, key, slot=slot, data=data)]))[0]
        self.assertEqual(r["outcome"], "accepted", r)

    def fill(self):
        self.p("prod.count", 101, {**CATTLE, "head": 120})
        self.p("prod.count", 102, {"line": 1, "species": "Calves", "head": 10})      # calves count as cattle (Bovine)
        self.p("prod.count", 104, {"line": 1, "species": "Sheep", "head": 60})
        self.p("prod.count", 103, {"line": 1, "species": "Horses", "head": 2})
        self.p("prod.carcass_condemnation", 1, {**CATTLE, "condition": "Cysticercosis", "number": 3})
        self.p("prod.carcass_condemnation", 2, {"line": 1, "species": "Sheep", "condition": "Cysticercosis", "number": 1})
        self.p("prod.carcass_condemnation", 3, {**CATTLE, "condition": "Bloodsplashing", "number": 2})
        self.p("prod.carcass_condemnation", 4, {"line": 1, "species": "Sheep", "none": True})
        self.p("prod.offal_condemnation", 1, {**CATTLE, "item": "Livers", "condition": "Fascioliasis", "number": 5})
        self.p("prod.offal_condemnation", 2, {**CATTLE, "item": "Lungs", "condition": "Fascioliasis", "number": 1})

    def facts(self):
        return {(f.finding, f.species, f.measure): f.value for f in DayFact.objects.filter(abattoir=self.ab_a, day=self.day)}

    def report(self, who, **params):
        self.client.force_login(who.user)
        res = self.client.get("/api/v1/manager/reports/run", {"period": "day", "date": self.day.isoformat(), **params})
        self.assertEqual(res.status_code, 200, res.content[:300])
        return res.json()

    def test_head_counts_and_condemnations_become_daily_totals(self):
        self.fill()
        self.assertEqual(refresh()["days"], 1)
        reg = registry()
        bovis, ovis, fluke = (reg.resolve("Cysticercosis", "Bovine").code, reg.resolve("Cysticercosis", "Sheep").code,
                              reg.resolve("Fascioliasis", "Bovine").code)
        self.assertNotEqual(bovis, ovis)                                      # the measles group is resolved by the carcass species
        f = self.facts()
        self.assertEqual((f[("PROD", "Bovine", "head")], f[("PROD", "Sheep", "head")], f[("PROD", "Horse", "head")]), (130, 60, 2))
        self.assertEqual((f[(bovis, "Bovine", "condemned")], f[(ovis, "Sheep", "condemned")]), (3, 1))
        self.assertEqual(f[(fluke, "Bovine", "offal_condemned")], 6)
        unlisted = reg.resolve_or_unlisted("Bloodsplashing", "Bovine").code
        self.assertEqual(f[(unlisted, "Bovine", "condemned")], 2)            # a condition on no list keeps its own code, never lost
        self.assertTrue(DayReported.objects.filter(abattoir=self.ab_a, day=self.day, source="postmortem").exists())
        self.assertFalse(DayReported.objects.filter(abattoir=self.ab_c, day=self.day, source="postmortem").exists())

    def test_a_report_by_condition_province_abattoir_and_period(self):
        self.fill()
        rep = self.report(self.ho, finding="measles", species="cattle")
        self.assertTrue(rep["what"]["has_source"])
        rows = {r["code"]: r for p in rep["sections"][0]["provinces"] for r in p["abattoirs"]}
        self.assertEqual(rows["INV-A"]["values"], {"condemned": 3, "offal_condemned": 0, "head": 130})
        self.assertEqual(rows["INV-A"]["rate"], "2.31")                       # 3 per 100 slaughtered
        self.assertIsNone(rows["INV-C"]["values"]["condemned"])               # no Production record: 'no report', never 0
        self.assertEqual(rows["INV-C"]["status"], "no_report")
        labels = [c["label"] for c in rep["sections"][0]["columns"]]
        self.assertIn("Carcasses, % of slaughtered", labels)                 # two '%' columns: whole carcasses and offal
        self.assertIn("Offal, % of slaughtered", labels)
        self.assertEqual(rows["INV-A"]["rate2"], "0.00")
        self.assertEqual({k["key"]: k for k in rep["kpis"]}["main"]["value"], "3 carcasses, 0 offal")
        rep = self.report(self.rm, finding="liver fluke", measure="offal_condemned", area="province", province="PN")
        self.assertEqual(sum(s["total"]["values"]["offal_condemned"] or 0 for s in rep["sections"]), 6)
        rep = self.report(self.rm, finding="measles", species="sheep", area="abattoir", abattoir="INV-A", period="month")
        self.assertEqual(rep["sections"][0]["total"]["values"]["condemned"], 1)
        rep = self.report(self.ho, finding="PROD")                            # animals slaughtered, each species on its own (never added)
        self.assertEqual({s["species"]: s["total"]["values"]["head"] for s in rep["sections"]}, {"Bovine": 130, "Sheep": 60, "Horse": 2})
        rep = self.report(self.ho, finding="animals slaughtered", species="horse")
        self.assertEqual(rep["sections"][0]["total"]["values"]["head"], 2)
        self.client.force_login(self.ho.user)
        opt = self.client.get("/api/v1/manager/reports/options").json()
        seen = [i for g in opt["topics"] for i in g["items"] if i["finding"].startswith("UNLISTED:")]
        self.assertTrue(any(i["measure"] == "condemned" and "bloodsplashing" in i["label"].lower() for i in seen), seen)
        self.assertTrue(any(i["id"] == "PROD|head" for g in opt["topics"] for i in g["items"]))
        self.assertIn({"code": "Horse", "label": "Horses (equine)"}, opt["species"])

    def test_an_offal_only_condition_shows_its_offal_percentage(self):
        """29 Nov 2026 walk-through: liver fluke (offal only) read as '0.00 % of slaughtered'. A condemnation report now has two '%'
        columns (carcasses, offal) and its tile names carcasses and offal, in the page and in the PDF / Excel / Word files."""
        self.fill()
        rep = self.report(self.ho, finding="liver fluke")                    # the default measure: whole carcasses
        cattle = next(s for s in rep["sections"] if s["species"] == "Bovine")
        a = {r["code"]: r for p in cattle["provinces"] for r in p["abattoirs"]}["INV-A"]
        self.assertEqual(a["values"], {"condemned": 0, "offal_condemned": 6, "head": 130})
        self.assertEqual((a["rate"], a["rate2"]), ("0.00", "4.62"))         # 6 offal per 130 cattle slaughtered
        self.assertEqual((cattle["total"]["rate"], cattle["total"]["rate2"]), ("0.00", "4.62"))
        self.assertEqual([c["key"] for c in cattle["columns"]][-2:], ["rate", "rate2"])
        main = next(k for k in rep["kpis"] if k["key"] == "main")
        self.assertIn("Cattle: 0 carcasses, 6 offal", main["sub"])
        self.assertTrue(any(n.startswith("'Offal, % of slaughtered' = offal condemned per 100") for n in rep["notes"]), rep["notes"])
        rep = self.report(self.ho, finding="liver fluke", measure="offal_condemned", species="cattle")
        a = {r["code"]: r for p in rep["sections"][0]["provinces"] for r in p["abattoirs"]}["INV-A"]
        self.assertEqual((a["rate"], a["rate2"]), ("4.62", "0.00"))         # offal chosen: its '%' first, the carcasses' second
        self.assertEqual([c["label"] for c in rep["sections"][0]["columns"]][-2:], ["Offal, % of slaughtered", "Carcasses, % of slaughtered"])
        from reports.exports import table_model
        cells = [r["cells"] for r in table_model(rep)["sections"][0]["rows"] if r.get("code") == "INV-A"][0]
        self.assertEqual(cells[-2:], ["4,62", "0,00"])                        # the files show both '%' columns

    def test_a_removed_row_leaves_the_totals_and_none_condemned_reports_a_zero(self):
        self.p("prod.count", 104, {"line": 1, "species": "Sheep", "head": 60})
        self.p("prod.carcass_condemnation", 1, {"line": 1, "species": "Sheep", "condition": "Abscessation", "number": 2})
        refresh()
        code = registry().resolve_or_unlisted("Abscessation", "Sheep").code
        self.assertEqual(self.facts()[(code, "Sheep", "condemned")], 2)
        self.p("prod.carcass_condemnation", 1, None)
        self.p("prod.carcass_condemnation", 2, {"line": 1, "species": "Sheep", "none": True})
        refresh()
        self.assertNotIn((code, "Sheep", "condemned"), self.facts())
        rep = self.report(self.ho, finding=code, measure="condemned", species="sheep", area="abattoir", abattoir="INV-A")
        self.assertEqual(rep["sections"][0]["total"]["values"]["condemned"], 0)    # reported, none: 0

    def test_the_rebuild_makes_the_same_totals(self):
        self.fill()
        refresh()
        before = self.facts()
        DayFact.objects.all().delete()
        call_command("report_rebuild", stdout=io.StringIO())
        self.assertEqual(self.facts(), before)
