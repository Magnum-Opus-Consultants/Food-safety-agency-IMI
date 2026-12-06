"""Reporting: the daily totals are made from the REAL ledger (messages through POST /api/v1/sync), kept up to date incrementally,
rebuilt by the command, and never written in the inspector's path (input and reporting are kept apart)."""
import io
import json
import uuid
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from formdefs.loader import load_form_file, publish
from ledger.tests.helpers import entry_msg, make_world, now_sa, open_msg, record_id_for, results, sync
from people.models import Assignment, Person
from reports.findings import registry
from reports.models import DayFact, DayReported, DayStatus, RefreshState
from reports.refresh import refresh

V2_FILE = Path(settings.BASE_DIR) / "formdefs" / "data" / "RM-MORNING-v2.json"
V2_LOT = json.loads((Path(settings.BASE_DIR).parent / "shared" / "rules-vectors.json").read_text(encoding="utf-8"))["v2"]["base_day"]["values"]["am.lot#1"]


class RefreshCase(TestCase):
    def setUp(self):
        make_world(self)                       # INV-A (province PN) and INV-C (province PS); inspectors, RMs, the IMI manager
        self.v2 = publish(load_form_file(V2_FILE))
        self.day = now_sa().date()
        self.rid = record_id_for(self.ab_a, self.day)
        r = results(sync(self, self.insp1, self.dev1, [open_msg(self, form_version=self.v2.pk)]))[0]
        assert r["outcome"] == "accepted", r
        self.ho = Person.create_with_user("ho-r", "ho-r (invented)", password=None)
        Assignment.objects.create(person=self.ho, role_id="ho", scope_type="national", scope_value="")

    def put(self, item, slot, value):
        r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, self.rid, item, slot, value, form_version=self.v2.pk)]))[0]
        assert r["outcome"] == "accepted", r
        return r

    def send(self, mtype, payload):
        m = {"message_id": str(uuid.uuid4()), "type": mtype, "record_id": self.rid, "entered_at": now_sa().isoformat(timespec="seconds"),
             "payload": payload, "form_version_id": str(self.v2.pk)}
        r = results(sync(self, self.insp1, self.dev1, [m]))[0]
        assert r["outcome"] == "accepted", r
        return r

    def facts(self, abattoir=None):
        ab = abattoir or self.ab_a
        return {(f.finding, f.species, f.measure): f.value for f in DayFact.objects.filter(abattoir=ab, day=self.day)}

    def fill(self):
        self.put("am.lot", 1, {**V2_LOT, "insp": "12", "doa": "1", "fit": "11", "action": "Vet informed (test)"})
        self.put("am.notifiable", 1, {"status": "confirmed", "disease": "Lumpy Skin Disease"})
        self.send("disease.report", {"species": "cattle", "lot": "Lot 1", "batch_size": 12, "cases": 2})
        self.send("nc.raise", {"area": "Lairage", "category": "Hygiene", "level": "Major", "description": "Dirty pens (test)",
                               "immediate_action": "Cleaned (test)"})

    def report(self, who, **params):
        self.client.force_login(who.user)
        res = self.client.get("/api/v1/manager/reports/run", params)
        assert res.status_code == 200, res.content[:300]
        return res.json()


class RefreshTests(RefreshCase):
    def test_the_inspectors_messages_write_nothing_for_reporting(self):
        before = (DayFact.objects.count(), DayReported.objects.count(), DayStatus.objects.count(), RefreshState.objects.count())
        with CaptureQueriesContext(connection) as ctx:
            self.fill()
        self.assertEqual((DayFact.objects.count(), DayReported.objects.count(), DayStatus.objects.count(), RefreshState.objects.count()), before)
        self.assertFalse([q["sql"] for q in ctx.captured_queries if "reports_" in q["sql"]], "the sync path touched a report table")

    def test_the_totals_come_from_the_current_ledger_values(self):
        self.fill()
        r = refresh()
        self.assertEqual(r["days"], 1)
        lsd = registry().resolve("lumpy skin disease").code
        f = self.facts()
        self.assertEqual(f[("AM", "Bovine", "inspected")], 12)
        self.assertEqual(f[("AM", "Bovine", "doa")], 1)
        self.assertEqual(f[("AM", "Bovine", "fit")], 11)
        self.assertEqual(f[("AM", "Bovine", "lots")], 1)
        self.assertEqual(f[(lsd, "", "notified")], 1)
        self.assertEqual(f[(lsd, "", "confirmed")], 1)
        self.assertEqual(f[(lsd, "Bovine", "cases")], 2)                 # "cattle" typed on the C015: the official species
        self.assertEqual(f[(lsd, "Bovine", "batch_size")], 12)
        self.assertEqual(f[("NC", "", "raised")], 1)
        self.assertEqual(f[("NC", "", "major")], 1)
        self.assertEqual(f[("MORNING", "", "opened")], 1)
        self.assertNotIn(("AM", "Bovine", "em"), f)                       # a zero is never stored
        self.assertEqual(set(DayReported.objects.filter(abattoir=self.ab_a, day=self.day).values_list("source", flat=True)),
                         {"morning", "notifiable", "antemortem"})
        self.assertFalse(DayReported.objects.filter(abattoir=self.ab_c).exists())       # INV-C sent nothing

    def test_only_what_changed_is_refreshed_and_a_change_is_picked_up(self):
        self.fill()
        self.assertEqual(refresh()["days"], 1)
        self.assertEqual(refresh()["days"], 0)                             # nothing new: nothing rebuilt
        self.put("am.lot", 2, {**V2_LOT, "lot": "Lot 2", "species": "Sheep", "insp": "30", "fit": "30"})
        self.assertEqual(refresh()["days"], 1)
        self.assertEqual(self.facts()[("AM", "Sheep", "inspected")], 30)
        self.put("am.lot", 2, {**V2_LOT, "lot": "Lot 2", "species": "Sheep", "insp": "25", "fit": "25"})
        refresh()
        self.assertEqual(self.facts()[("AM", "Sheep", "inspected")], 25)   # the CURRENT value counts, not the sum of every change
        # a day opened at the other abattoir (no ledger line yet) is found too, and counts as "reported" for the Morning only
        rid_c = record_id_for(self.ab_c, self.day)
        results(sync(self, self.insp3, self.dev3, [open_msg(self, abattoir=self.ab_c, form_version=self.v2.pk)]))
        self.assertEqual(refresh()["days"], 1)
        self.assertEqual(set(DayReported.objects.filter(abattoir=self.ab_c).values_list("source", flat=True)), {"morning"})
        self.assertTrue(rid_c)

    def test_the_rebuild_command_gives_the_same_totals(self):
        self.fill()
        refresh()
        before = self.facts()
        DayFact.objects.all().delete()
        call_command("report_rebuild", stdout=io.StringIO())
        self.assertEqual(self.facts(), before)
        self.assertIsNotNone(RefreshState.objects.get(id=1).last_rebuild_at)
        call_command("report_worker", "--once", stdout=io.StringIO())     # the worker's one pass runs cleanly
        self.assertEqual(self.facts(), before)

    def test_the_report_catches_up_by_itself_and_says_who_has_not_reported(self):
        self.fill()                                                       # no refresh called: the report's own catch-up does it
        rep = self.report(self.imi, finding="Lumpy skin disease", species="cattle", period="day", date=self.day.isoformat())
        self.assertEqual(len(rep["sections"]), 1)                          # one species chosen: one table
        rows = {r["code"]: r for p in rep["sections"][0]["provinces"] for r in p["abattoirs"]}
        self.assertEqual(rows["INV-A"]["values"]["cases"], 2)
        self.assertEqual(rows["INV-A"]["values"]["notified"], 1)
        self.assertEqual(rows["INV-A"]["values"]["inspected"], 12)
        self.assertEqual(rows["INV-A"]["rate"], "16.67")
        self.assertEqual(rows["INV-C"]["status"], "no_report")
        self.assertIsNone(rows["INV-C"]["values"]["cases"])
        self.assertEqual(rep["reported_line"], "1 of 2 reported")
        self.assertEqual([d["code"] for d in rep["did_not_report"]], ["INV-C"])
        self.assertIsNotNone(rep["data_updated_at"])
        # the regional manager of PS sees only INV-C; PN's only INV-A
        self.assertEqual([r["code"] for p in self.report(self.rm_s, finding="NC", period="day")["sections"][0]["provinces"] for r in p["abattoirs"]], ["INV-C"])
        rn = self.report(self.rm, finding="NC", period="day")
        self.assertEqual([r["code"] for p in rn["sections"][0]["provinces"] for r in p["abattoirs"]], ["INV-A"])
        self.assertEqual(rn["sections"][0]["total"]["values"]["major"], 1)

    def test_an_old_form_disease_name_is_never_guessed(self):
        self.put("am.notifiable", 1, {"status": "suspected", "disease": "Swine Fever"})       # the v1/v2 placeholder name
        refresh()
        code = registry().resolve_or_unlisted("Swine Fever").code
        self.assertFalse(code.startswith("C-"), code)                                        # never the condemnation 'Fever'
        self.assertEqual(self.facts()[(code, "", "notified")], 1)
        self.assertEqual(self.facts()[(code, "", "suspected")], 1)

    def test_provinces_only(self):
        self.fill()
        refresh()
        self.assertEqual(self.facts()[("NC", "", "major")], 1)
        rep = self.report(self.ho, finding="NC", period="day", detail="provinces")
        self.assertEqual(rep["sections"][0]["provinces"][0]["abattoirs"], [])          # provinces only: no abattoir rows
        self.assertEqual(rep["sections"][0]["total"]["values"]["raised"], 1)
        self.assertEqual([d["code"] for d in rep["did_not_report"]], ["INV-C"])          # still listed by name
