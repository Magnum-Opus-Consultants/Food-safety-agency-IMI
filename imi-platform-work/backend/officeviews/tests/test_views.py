"""The office design's National morning view, Daily records and Schedule 8 and 9 (officeviews): who may read them, the scope, and the
numbers, made from the REAL ledger (messages through the sync code, on fixed past days by setting the clock as the seed does).
Invented data only."""
import datetime
import io
import uuid
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from ledger.sync import SA, process_call
from ledger.tests.helpers import full_morning_msgs, make_world, person, record_id_for
from officeviews.models import StaffAction
from people.models import DatabaseKind

MON, TUE = datetime.date(2026, 11, 23), datetime.date(2026, 11, 24)      # a Monday and a Tuesday, both in the past


class World(TestCase):
    def setUp(self):
        make_world(self)            # INV-A (province PN; Line 1: Cattle, Sheep), INV-C (province PS); insp1, insp2 at A, insp3 at C
        self.neo = person("neo1", [("neo", "national", "")])
        self.ind = person("ind1", [("industry", "abattoir", "INV-A")])
        self.ho = person("ho1", [("ho", "national", "")])
        self.vet = person("vet1", [("veterinarian", "abattoir", "INV-C")])
        self.ab_a.lines.update(species=["Cattle", "Calves", "Sheep"])

    # ---------------- sending as the phone on a given day ----------------
    def send(self, who, dev, day, messages, hh=9):
        at = datetime.datetime.combine(day, datetime.time(hh, 0), tzinfo=SA)
        with mock.patch("django.utils.timezone.now", return_value=at.astimezone(datetime.timezone.utc)):
            res = process_call(who, dev, {"device_id": str(dev.device_id), "device_time": at.isoformat(), "app_version": "test",
                                          "messages": [{**m, "entered_at": at.isoformat()} for m in messages]})["results"]
        assert all(r["outcome"] == "accepted" for r in res), res
        return res

    def m(self, mtype, rid, payload):
        return {"message_id": str(uuid.uuid4()), "type": mtype, "record_id": rid, "entered_at": "", "base_chain_seq": None,
                "urgent": False, "payload": payload, "form_version_id": str(self.v1.pk)}

    def open_day(self, ab, day, who, dev):
        rid = record_id_for(ab, day)
        self.send(who, dev, day, [self.m("day.open", rid, {"abattoir_id": str(ab.abattoir_id), "record_date": day.isoformat(), "shift": "Shift 1"})], hh=6)
        return rid

    def prod(self, who, dev, day, rid, key, slot, data):
        return self.send(who, dev, day, [self.m("entry.set", rid, {"item_key": key, "slot": slot, "data": data})])

    def fill_a_monday(self):
        """INV-A on Monday: cattle 120, calves 10, sheep 60 on line 1; condemnations by condition; a lot with 2 dead on arrival (v1 lot:
        no species, so it belongs to... several species: left out) and the checks of a low abattoir."""
        rid = self.open_day(self.ab_a, MON, self.insp1, self.dev1)
        c = {"line": 1, "species": "Cattle"}
        for key, slot, data in [("prod.count", 101, {**c, "head": 120}), ("prod.count", 102, {"line": 1, "species": "Calves", "head": 10}),
                                ("prod.count", 104, {"line": 1, "species": "Sheep", "head": 60}),
                                ("prod.carcass_condemnation", 1, {**c, "condition": "Cysticercosis", "number": 3}),
                                ("prod.carcass_condemnation", 2, {"line": 1, "species": "Calves", "condition": "Cysticercosis", "number": 1}),
                                ("prod.carcass_condemnation", 3, {"line": 1, "species": "Sheep", "condition": "Bruising/Injuries", "number": 2}),
                                ("prod.offal_condemnation", 1, {**c, "item": "Livers", "condition": "Fascioliasis", "number": 5}),
                                ("prod.offal_condemnation", 2, {**c, "item": "Lungs", "condition": "Pneumonia", "number": 1}),
                                ("prod.post_mortem_done", 1, {"line": 1, "answer": "yes"})]:
            self.prod(self.insp1, self.dev1, MON, rid, key, slot, data)
        return rid

    def get(self, who, url, status=200):
        self.client.force_login(who.user)
        res = self.client.get(url)
        self.assertEqual(res.status_code, status, res.content[:400])
        return res.json() if status == 200 else res


class PermissionTests(World):
    def test_an_inspector_and_a_stranger_read_nothing(self):
        for url in ("/api/v1/office/views/morning", "/api/v1/office/views/daily", "/api/v1/office/views/schedules"):
            self.get(self.insp1, url, 403)                      # the inspector's own record only (record.read.own), not the office views
            self.client.logout()
            self.assertIn(self.client.get(url).status_code, (401, 403))

    def test_every_office_role_reads_its_own_scope(self):
        for who in (self.rm, self.arm, self.imi, self.peo, self.neo, self.ind, self.ho, self.vet):
            for url in ("/api/v1/office/views/morning", "/api/v1/office/views/daily", "/api/v1/office/views/schedules?mode=s8",
                        "/api/v1/office/views/schedules?mode=s9"):
                self.get(who, url)

    def test_the_staff_card_is_fsa_internal(self):
        self.fill_a_monday()
        url = f"/api/v1/office/views/morning?date={MON.isoformat()}"
        for who in (self.rm, self.arm, self.imi, self.ho):
            self.assertIn("staff", self.get(who, url), who)
        for who in (self.peo, self.neo, self.ind, self.vet):    # never the PEO, the NEO or industry (as the evaluations)
            self.assertNotIn("staff", self.get(who, url), who)

    def test_only_fsa_managers_record_an_action(self):
        body = {"person_id": str(self.insp2.person_id), "abattoir": "INV-A", "date": MON.isoformat(), "action": "Written warning"}
        for who in (self.peo, self.neo, self.ind, self.vet, self.insp1):
            self.client.force_login(who.user)
            self.assertEqual(self.client.post("/api/v1/office/views/staff-action", body, content_type="application/json").status_code, 403)
        self.assertFalse(StaffAction.objects.exists())


class ScopeTests(World):
    def test_a_regional_manager_sees_his_province_only(self):
        d = self.get(self.rm, "/api/v1/office/views/morning")
        self.assertEqual({p["name"] for p in d["provinces"] if p["in_view"]}, {"PN"})
        self.assertIn("Gauteng", [p["name"] for p in d["provinces"]])             # all nine listed, outside the view not choosable
        self.assertFalse(next(p for p in d["provinces"] if p["name"] == "Gauteng")["in_view"])
        self.assertEqual([a["code"] for a in self.get(self.rm, "/api/v1/office/views/daily")["abattoirs"]], ["INV-A"])
        self.get(self.rm, "/api/v1/office/views/morning?province=PS", 403)
        self.get(self.rm, "/api/v1/office/views/daily?abattoir=INV-C", 403)
        self.get(self.rm, "/api/v1/office/views/schedules?abattoir=INV-C", 403)
        self.assertNotIn("national_overview", d)

    def test_industry_sees_only_its_own_abattoir(self):
        d = self.get(self.ind, "/api/v1/office/views/daily")
        self.assertEqual([a["code"] for a in d["abattoirs"]], ["INV-A"])
        self.assertEqual([a["code"] for a in d["all_abattoirs"]], ["INV-A"])
        self.assertEqual([p["name"] for p in d["provinces"] if p["in_view"]], ["PN"])
        self.get(self.ind, "/api/v1/office/views/daily?abattoir=INV-C", 403)

    def test_the_neo_sees_all_provinces_and_the_national_overview(self):
        self.fill_a_monday()
        d = self.get(self.neo, f"/api/v1/office/views/morning?date={MON.isoformat()}")
        self.assertTrue(all(p["in_view"] for p in d["provinces"]))
        nat = {r["province"]: r for r in d["national_overview"]}
        self.assertEqual(len(nat), 11)                                           # the nine provinces and the two invented ones
        self.assertEqual(nat["PN"]["s8"]["abattoirs"], 1)
        self.assertEqual({s["species"]: s["head"] for s in nat["PN"]["s8"]["species"]}, {"Cattle": 120, "Calves": 10, "Sheep": 60})
        self.assertEqual(nat["PN"]["s9"]["species"], [])                         # Schedule 9 kept apart
        self.assertEqual(nat["Gauteng"]["abattoirs"], 0)
        one = self.get(self.neo, f"/api/v1/office/views/morning?date={MON.isoformat()}&province=PS")
        self.assertNotIn("national_overview", one)                               # one province chosen: its detail


class NumberTests(World):
    def test_morning_counts_reported_expected_and_species_apart(self):
        self.fill_a_monday()
        d = self.get(self.ho, f"/api/v1/office/views/morning?date={MON.isoformat()}")
        self.assertEqual(sorted(a["code"] for a in d["expected"]), ["INV-A", "INV-C"])     # both slaughter on a Monday (the default)
        self.assertEqual(d["reported"], ["INV-A"])
        self.assertEqual([(a["code"], a["inspector"]) for a in d["missing"]], [("INV-C", "insp3 (invented)")])
        self.assertEqual(d["unsigned"], 1)                                                  # the day is not closed with a signature
        sp = {r["species"]: r for r in d["species"]}
        self.assertEqual(list(sp), ["Cattle", "Calves", "Sheep"])                            # cattle and calves on their own lines
        self.assertEqual((sp["Cattle"]["head"], sp["Cattle"]["carcass"], sp["Cattle"]["offal"]), (120, 3, 6))
        self.assertEqual((sp["Calves"]["head"], sp["Calves"]["carcass"]), (10, 1))
        self.assertEqual((sp["Sheep"]["head"], sp["Sheep"]["carcass"], sp["Sheep"]["offal"]), (60, 2, 0))
        self.assertNotIn("total", d)
        pn = next(p for p in d["by_province"] if p["province"] == "PN")
        self.assertEqual((pn["reported"], pn["expected"]), (1, 1))
        sat = self.get(self.ho, "/api/v1/office/views/morning?date=2026-11-28")             # a Saturday: nobody expected
        self.assertEqual((sat["expected"], sat["records"]), ([], 0))
        self.assertEqual(sat["last_record_day"]["date"], MON.isoformat())

    def test_a_change_on_the_phone_counts_the_latest_row(self):
        rid = self.fill_a_monday()
        self.prod(self.insp1, self.dev1, MON, rid, "prod.count", 101, {"line": 1, "species": "Cattle", "head": 125})
        self.prod(self.insp1, self.dev1, MON, rid, "prod.carcass_condemnation", 3, None)          # a removed row does not count
        d = self.get(self.ho, f"/api/v1/office/views/morning?date={MON.isoformat()}")
        sp = {r["species"]: r for r in d["species"]}
        self.assertEqual(sp["Cattle"]["head"], 125)
        self.assertEqual(sp["Sheep"]["carcass"], 0)

    def test_daily_rows_per_line_and_species_with_conditions_and_history(self):
        self.fill_a_monday()
        d = self.get(self.rm, f"/api/v1/office/views/daily?abattoir=INV-A&month=2026-11")
        self.assertEqual(d["abattoir"]["code"], "INV-A")
        self.assertEqual(len(d["rows"]), 1)
        rec = d["rows"][0]
        self.assertEqual((rec["date"], rec["day"], rec["signed"]), (MON.isoformat(), "Mon", None))
        line = rec["lines"][0]
        self.assertEqual([s["species"] for s in line["species"]], ["Cattle", "Calves", "Sheep"])
        cattle = line["species"][0]
        self.assertEqual(cattle["carcass_rows"], [{"condition": "Cysticercosis", "number": 3}])
        self.assertEqual(cattle["offal_rows"], [{"item": "Livers", "condition": "Fascioliasis", "number": 5},
                                                {"item": "Lungs", "condition": "Pneumonia", "number": 1}])
        self.assertEqual(line["checks"], [1, 1])                                  # a Low abattoir: the post-mortem question
        self.assertEqual([h["what"] for h in rec["history"]][:2], ["Record opened on the phone (Shift 1)", "Production capture started"])
        self.assertEqual(rec["history"][-1]["what"], "Not signed yet")
        self.assertEqual({r["species"]: r["head"] for r in d["summary"]}, {"Cattle": 120, "Calves": 10, "Sheep": 60})
        self.assertEqual(d["slaughter_days"], 1)
        self.assertEqual([m["value"] for m in d["months"]][-1], f"{datetime.date.today().year}-{datetime.date.today().month:02d}")

    def test_dead_on_arrival_from_the_ante_mortem_lot(self):
        rid = self.open_day(self.ab_c, TUE, self.insp3, self.dev3)
        vals = full_morning_msgs(self, rid, {"am.lot#1": {"lot": "L1", "insp": "14", "doa": "2", "dip": "1", "em": "0", "fit": "11"}})
        self.send(self.insp3, self.dev3, TUE, [{**x, "record_id": rid} for x in vals])
        self.prod(self.insp3, self.dev3, TUE, rid, "prod.count", 101, {"line": 1, "species": "Cattle", "head": 11})
        d = self.get(self.ho, f"/api/v1/office/views/schedules?mode=s8&abattoir=INV-C&month=2026-11")
        b = d["blocks"][0]
        self.assertEqual((b["species"], b["head"], b["doa"], b["dip"]), ("Cattle", 11, 2, 1))   # a v1 lot: the day's only species

    def test_schedule_8_by_condition_and_schedule_9_kept_apart(self):
        self.fill_a_monday()
        d = self.get(self.ho, "/api/v1/office/views/schedules?mode=s8&month=2026-11")
        self.assertEqual([a["code"] for a in d["group"]], ["INV-A", "INV-C"])
        self.assertEqual(d["slaughter_days"], 1)
        blocks = {b["species"]: b for b in d["blocks"]}
        self.assertEqual(list(blocks), ["Cattle", "Calves", "Sheep"])
        self.assertEqual(blocks["Cattle"]["conds"], [{"condition": "Cysticercosis", "whole": 3, "off": {}},
                                                     {"condition": "Fascioliasis", "whole": 0, "off": {"Livers": 5}},
                                                     {"condition": "Pneumonia", "whole": 0, "off": {"Lungs": 1}}])
        self.assertIn("Tuberculosis", d["conditions"])
        self.assertEqual(len(d["offal_items"]), 11)
        self.assertNotIn("history", d)                                            # all abattoirs: no one form's history
        one = self.get(self.ho, "/api/v1/office/views/schedules?mode=s8&abattoir=INV-A&month=2026-11")
        self.assertEqual(one["abattoir"], "INV-A")
        self.assertTrue(one["history"])
        s9 = self.get(self.ho, "/api/v1/office/views/schedules?mode=s9&month=2026-11")
        self.assertEqual((s9["group"], s9["split"], s9["definition"]), ([], [], None))
        self.get(self.ho, "/api/v1/office/views/schedules?mode=s7", 400)


class StaffTests(World):
    def test_who_completed_and_who_missed(self):
        rid = self.fill_a_monday()                                               # insp1 sent; insp2 sent nothing
        d = self.get(self.rm, f"/api/v1/office/views/morning?date={MON.isoformat()}")["staff"]
        rows = {x["name"]: x for x in d["all"]}
        self.assertEqual(rows["insp1 (invented)"]["today"]["st"], "done")
        self.assertEqual(rows["insp2 (invented)"]["today"]["st"], "no")             # after 10:00 the next morning: a missed day
        self.assertEqual((d["expected"], d["done"], d["missed"]), (2, 1, 1))
        self.assertEqual([x["name"] for x in d["open"]], ["insp2 (invented)"])
        self.assertFalse(d["before_deadline"])
        self.assertTrue(d["can_act"])
        self.assertTrue(rid)

    def test_a_person_listed_without_a_sign_in_is_not_expected(self):
        from people.models import Assignment, Person
        p = Person.create_with_user("nologin1", "nologin1 (invented)", password=None, has_login=False)
        Assignment.objects.create(person=p, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        self.fill_a_monday()
        d = self.get(self.rm, f"/api/v1/office/views/morning?date={MON.isoformat()}")["staff"]
        rows = {x["name"]: x for x in d["all"]}
        self.assertEqual(rows["nologin1 (invented)"]["today"]["st"], "nologin")
        self.assertEqual((d["expected"], d["missed"], d["no_login"]), (2, 1, 1))     # he cannot send from a phone: not counted as missed

    def test_an_action_is_kept_with_who_and_when(self):
        self.fill_a_monday()
        body = {"person_id": str(self.insp2.person_id), "abattoir": "INV-A", "date": MON.isoformat(), "action": "Called: told to complete it today"}
        self.client.force_login(self.rm.user)
        r = self.client.post("/api/v1/office/views/staff-action", body, content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        r = self.client.post("/api/v1/office/views/staff-action", {**body, "action": "Written warning"}, content_type="application/json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(StaffAction.objects.count(), 2)                         # a new row each time: the older one is the history
        d = self.get(self.rm, f"/api/v1/office/views/morning?date={MON.isoformat()}")["staff"]
        x = d["open"][0]
        self.assertEqual((x["action"]["action"], x["action"]["by"]), ("Written warning", "rm1 (invented)"))
        bad = self.client.post("/api/v1/office/views/staff-action", {**body, "action": "Fired"}, content_type="application/json")
        self.assertEqual(bad.status_code, 400)
        other = self.client.post("/api/v1/office/views/staff-action", {**body, "abattoir": "INV-C", "person_id": str(self.insp3.person_id)},
                                 content_type="application/json")
        self.assertEqual(other.status_code, 403)                                 # not his province


class SeedTests(TestCase):
    def setUp(self):
        make_world(self)

    def test_the_seed_plays_days_through_the_sync_code_and_runs_twice(self):
        self.assertEqual(DatabaseKind.objects.get(id=1).kind, "invented")       # the test runner marks the test database
        out = io.StringIO()
        call_command("seed_officeviews", "--from", "2026-11-23", "--to", "2026-11-24", "--abattoir", "INV-C", stdout=out)
        from ledger.models import DailyRecord, Entry
        n = DailyRecord.objects.filter(abattoir=self.ab_c).count()
        self.assertGreaterEqual(n, 1)
        self.assertTrue(Entry.objects.filter(record__abattoir=self.ab_c, part="production", item_key="prod.count").exists())
        call_command("seed_officeviews", "--from", "2026-11-23", "--to", "2026-11-24", "--abattoir", "INV-C", stdout=io.StringIO())
        self.assertEqual(DailyRecord.objects.filter(abattoir=self.ab_c).count(), n)          # safe to run twice
        self.assertIn("0 message(s) refused", out.getvalue())

    def test_the_seed_refuses_a_database_not_marked_invented(self):
        with mock.patch("officeviews.management.commands.seed_officeviews.current_kind", return_value="real"):
            with self.assertRaises(CommandError):
                call_command("seed_officeviews", "--from", "2026-11-23", "--to", "2026-11-24", stdout=io.StringIO())
        with mock.patch("officeviews.management.commands.seed_officeviews.current_kind", return_value=None):
            with self.assertRaises(CommandError):
                call_command("seed_officeviews", "--from", "2026-11-23", "--to", "2026-11-24", stdout=io.StringIO())


class SpeedTests(World):
    """Coordinator, 30 Nov 2026: every section ready at once. The number of queries does not grow with the number of day records or
    their entries (one read per table, not one per record)."""

    def queries(self, who, url):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        self.client.force_login(who.user)
        counts = []
        for _ in range(2):              # the smaller of two calls: the sign-in middleware may write the session's clock on one of them
            with CaptureQueriesContext(connection) as q:
                self.assertEqual(self.client.get(url).status_code, 200)
            counts.append(len(q.captured_queries))
        self.last_sql = [x["sql"][:160] for x in q.captured_queries]
        return min(counts)

    def test_queries_do_not_grow_with_the_records(self):
        self.fill_a_monday()
        urls = ["/api/v1/office/views/schedules?mode=s8&month=2026-11", "/api/v1/office/views/daily?abattoir=INV-A&month=2026-11"]
        before = [self.queries(self.ho, u) for u in urls]
        rid = self.open_day(self.ab_a, TUE, self.insp1, self.dev1)
        for slot, sp, n in ((101, "Cattle", 50), (102, "Calves", 4), (104, "Sheep", 20)):
            self.prod(self.insp1, self.dev1, TUE, rid, "prod.count", slot, {"line": 1, "species": sp, "head": n})
        rid_c = self.open_day(self.ab_c, TUE, self.insp3, self.dev3)
        self.prod(self.insp3, self.dev3, TUE, rid_c, "prod.count", 101, {"line": 1, "species": "Cattle", "head": 9})
        self.assertEqual([self.queries(self.ho, u) for u in urls], before)
        d = self.get(self.ho, "/api/v1/office/views/schedules?mode=s8&month=2026-11")
        self.assertEqual(d["slaughter_days"], 3)
        self.assertEqual({r["species"]: r["head"] for r in d["split"]}, {"Cattle": 179, "Calves": 14, "Sheep": 80})
