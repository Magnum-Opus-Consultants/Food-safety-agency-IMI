"""Production build (spec "Production build spec (29 Nov 2026)"; Louis's go-ahead 29 Nov 2026; his clickable design of 12 Nov 2026).

The definition (data) and its route; set-up's tier, lines and definition version; the content checks of every Production item key; the
latest message per (item_key, slot) wins and data null removes a row; flags never refuse; the lock (instruction_active) first, then
NEW: nothing after the day is closed (record_closed), program AND database, while the vet's lines still flow in (R30); the notifiable
alert from prod.notifiable and from a whole-carcass condemnation on the trigger list; prod.detained still works with vet.marked; the
record's Production summary with the design's open issues; the manager's day list; every Production line in plain words.
All people, abattoirs and carcasses are INVENTED."""
import importlib

from django.db import DatabaseError, IntegrityError, transaction

from alerts.models import Alert, AlertDelivery
from ledger import proddef as P
from ledger.models import Entry
from people.auth import new_phone_session
from people.models import Abattoir, SlaughterLine

from .helpers import PROD_VALID, person, prod_msg, raw_sql, results, sync
from .test_close_and_corrections import SIG
from .test_decisions import MorningCase


class ProductionCase(MorningCase):
    decided = True

    def setUp(self):
        super().setUp()
        if self.decided:
            self.decide("may")

    def p(self, key, slot=None, data="valid", who=None, dev=None):
        return results(sync(self, who or self.insp1, dev or self.dev1, [prod_msg(self, self.rid, key, slot=slot, data=data)]))[0]

    def ok(self, key, slot=None, data="valid"):
        r = self.p(key, slot, data)
        self.assertEqual(r["outcome"], "accepted", r)
        return r

    def refused(self, key, slot, data, code):
        r = self.p(key, slot, data)
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", code), (key, slot, data, r))

    def prod(self):
        return self.state()["production"]

    def tier(self, t):
        Abattoir.objects.filter(pk=self.ab_a.pk).update(tier=t)

    def close(self):
        r = self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]
        self.assertEqual(r["outcome"], "accepted", r)


CATTLE = {"line": 1, "species": "Cattle"}


# ---------------- the definition, its route and set-up ----------------
class DefinitionTests(ProductionCase):
    decided = False

    def test_the_definition_holds_the_designs_lists(self):
        d = P.definition("red_meat")
        self.assertEqual((d["code"], d["version_no"], d["species_group"]), ("RM-PRODUCTION", 1, "red_meat"))
        self.assertEqual([s["code"] for s in d["species"]], ["Cattle", "Calves", "Horses", "Sheep", "Goats", "Pigs (porkers)"])
        self.assertEqual([s["unit_factor"] for s in d["species"]], [1, 0.5, 1, 0.1667, 0.1667, 0.25])
        self.assertEqual([s["unit_hint"] for s in d["species"]], ["1 = 1 unit", "2 = 1 unit", "1 = 1 unit", "6 = 1 unit", "6 = 1 unit", "4 = 1 unit"])
        items = d["conditions"]["items"]
        self.assertEqual((len(items), len(set(items)), items[0], items[-1]), (49, 49, "Abnormal Pigmentation", "Other"))
        self.assertEqual(d["conditions"]["source"], "Schedule 8, red meat (DAFF national form, revised Oct 2014)")
        for c in ("Bloodsplashing", "Cysticercosis", "Lymphadenitis (Caseous)", "Septicaemia/toxaemia", "Wet carcass syndrome", "Tail bite necrosis"):
            self.assertIn(c, items)
        self.assertEqual(d["offal_items"], ["Heads", "Kidneys", "Lungs", "Spleens", "Tongues", "Tripes", "Hearts", "Livers", "Skirts", "Tails", "Intestines"])
        lim = d["limits"]
        self.assertEqual((lim["stun_max_seconds"], lim["stun_regulation"], lim["bleed_unit"], lim["max_decimals"]),
                         (60, "red meat regulation 74(1)", "minutes", 2))
        self.assertEqual(lim["bleed_min"], {"Cattle": 8, "Horses": 8, "Calves": 6, "Pigs (porkers)": 6, "Sheep": 6})
        self.assertNotIn("Goats", lim["bleed_min"])                         # goats are not named in regulation 75: no limit
        self.assertTrue(lim["bleed_note"].startswith("Minimum or maximum: to be confirmed with McAuley. Built as red meat regulation 75 reads"))
        self.assertEqual(d["checks"]["low"], [])
        self.assertEqual([c["id"] for c in d["checks"]["medium"]], ["ster1", "bone1", "ster2", "bone2"])
        self.assertEqual([c["id"] for c in d["checks"]["high"]], ["ster", "bone", "thermo", "disp"])
        for c in d["checks"]["medium"] + d["checks"]["high"]:
            self.assertEqual(set(c), {"id", "name", "when", "unit"})           # checksFor without val / ok / due
        self.assertEqual(d["post_mortem_question"], "Post-mortem inspection done on all carcasses on this line today?")
        self.assertEqual(d["notifiable_trigger"], ["Brucellosis", "Lumpy Skin Disease", "Swine Fever", "Tuberculosis"])
        self.assertTrue(all(t in items for t in d["notifiable_trigger"]))
        self.assertIn("vet's decision", d["detained_note"])
        self.assertEqual(d["sampling_note"], "How many animals are sampled, and how often, is to be confirmed (the old SOP-B001 form was a weekly grid).")
        self.assertFalse([k for k in d if k.startswith("_")])                  # the file's notes are not served
        self.assertIsNone(P.definition("poultry"))
        self.assertEqual((P.units_of(d, "Sheep", 600), P.units_of(d, "Calves", 3), P.units_of(d, "Pigs (porkers)", 10)), (100, 1.5, 2.5))

    def test_the_route_needs_form_read_and_works_with_a_phone_pass_or_the_office_session(self):
        url = "/api/v1/production/definition?species_group=red_meat"
        self.client.logout()
        self.assertIn(self.client.get(url).status_code, (401, 403))
        self.client.force_login(self.insp1.user)                            # a session
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()["code"], r.json()["version_no"]), ("RM-PRODUCTION", 1))
        self.assertEqual(r["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/api/v1/production/definition").status_code, 400)
        self.assertEqual(self.client.get("/api/v1/production/definition?species_group=poultry").status_code, 404)
        self.client.force_login(self.rm.user)                               # a manager reads it too (form.read)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.logout()
        _, tok = new_phone_session(self.insp1, "phone (test)")             # the phone's pass
        r = self.client.get(url, HTTP_AUTHORIZATION=f"Bearer {tok}", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["conditions"]["items"]), 49)
        from django.contrib.auth import get_user_model
        self.client.force_login(get_user_model().objects.create_user("no-person-user"))
        self.assertEqual(self.client.get(url).status_code, 403)             # no person, no permission

    def test_setup_gives_tier_species_group_lines_vets_and_the_definition_version(self):
        from people.models import Assignment, Person
        vet = person("vet-s", [("veterinarian", "abattoir", "INV-A")])
        nl = Person.create_with_user("vet-snl", "Dr Paper Only (invented)", password=None, has_login=False)
        Assignment.objects.create(person=nl, role_id="veterinarian", scope_type="abattoir", scope_value="INV-A")
        person("vet-other", [("veterinarian", "abattoir", "INV-C")])
        self.client.force_login(self.insp1.user)
        su = self.client.get("/api/v1/setup").json()
        a = next(x for x in su["abattoirs"] if x["code"] == "INV-A")
        self.assertEqual((a["tier"], a["species_group"]), ("low", "red_meat"))
        self.assertEqual(a["lines"], [{"line_no": 1, "name": "Line 1", "species": ["Cattle", "Sheep"]}])
        # the abattoir's vet list (vet.py vet_list: with and without a login), for "Record the vet's decision" (orchestrator, 29 Nov 2026)
        self.assertEqual(a["vets"], [{"person_id": str(nl.pk), "display_name": "Dr Paper Only (invented)", "has_login": False},
                                     {"person_id": str(vet.pk), "display_name": "vet-s (invented)", "has_login": True}])
        self.assertEqual(su["forms"]["RM-PRODUCTION"]["version_no"], 1)
        self.assertEqual(su["forms"]["RM-PRODUCTION"]["species_group"], "red_meat")
        self.assertEqual(su["production_definitions"], {"red_meat": {"code": "RM-PRODUCTION", "version_no": 1}})
        self.assertIsNotNone(su["forms"]["RM-MORNING"])                      # unchanged

    def test_lines_have_a_stable_number_and_set_up_order(self):
        SlaughterLine.objects.create(abattoir=self.ab_a, name="Line 10", species=["Pigs (porkers)"])
        SlaughterLine.objects.create(abattoir=self.ab_a, name="Line 2", species=["Sheep", "Goats"])
        self.client.force_login(self.insp1.user)
        lines = next(x for x in self.client.get("/api/v1/setup").json()["abattoirs"] if x["code"] == "INV-A")["lines"]
        self.assertEqual([(x["line_no"], x["name"]) for x in lines], [(1, "Line 1"), (2, "Line 10"), (3, "Line 2")])   # a new line: the next number
        with self.assertRaises(IntegrityError), transaction.atomic():
            SlaughterLine.objects.create(abattoir=self.ab_a, name="Line 99", species=[], line_no=1)                     # unique per abattoir
        mig = importlib.import_module("people.migrations.0119_slaughterline_line_no")
        self.assertEqual(sorted(["Line 10", "Line 2", "Line 1", "Cattle line"], key=mig._natural),
                         ["Cattle line", "Line 1", "Line 2", "Line 10"])        # existing lines were numbered as a person reads them


# ---------------- content checks ----------------
class ContentTests(ProductionCase):
    def test_every_kind_is_accepted_with_valid_data(self):
        self.tier("medium")
        for key in sorted(PROD_VALID):
            with self.subTest(key=key):
                r = self.ok(key)
                self.assertEqual(r["flags"], [])
        self.assertEqual(Entry.objects.filter(part="production").count(), len(PROD_VALID))

    def test_the_latest_message_per_row_wins_and_nothing_is_overwritten(self):
        self.ok("prod.count", 101, {**CATTLE, "head": 12})
        self.ok("prod.count", 101, {**CATTLE, "head": 20})
        self.assertEqual(self.prod()["lines"][0]["species"][0]["head"], 20)
        self.assertEqual([e.value_json["head"] for e in Entry.objects.filter(item_key="prod.count").order_by("entered_at", "entry_id")
                          if "head" in e.value_json].count(12), 1)          # the first line stays in the ledger
        self.assertEqual(Entry.objects.filter(item_key="prod.count").count(), 2)

    def test_data_null_removes_a_row(self):
        self.ok("prod.carcass_condemnation", 3, {**CATTLE, "condition": "Abscessation", "number": 2})
        self.assertEqual(self.prod()["lines"][0]["species"][0]["carcass"]["total"], 2)
        self.ok("prod.carcass_condemnation", 3, None)
        self.assertEqual(self.prod()["lines"][0]["species"][0]["carcass"], {"total": 0, "none": False, "none_slot": None, "rows": []})
        self.assertEqual(Entry.objects.filter(item_key="prod.carcass_condemnation").count(), 2)
        self.assertEqual(Entry.objects.filter(item_key="prod.carcass_condemnation", value_json={"cleared": True}).count(), 1)

    def test_the_payload_shape(self):
        """The older probe payload ({"value": ...}) is malformed now; so is a payload without data, data that is not an object or null,
        and any other key next to data."""
        from .helpers import entry_msg
        for payload, code in (({"value": "12"}, "malformed"), ({}, "malformed"), ({"data": [1]}, "malformed"),
                              ({"data": {**CATTLE, "head": 1}, "answer": "x"}, "malformed")):
            r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, self.rid, "prod.count", 101, payload)]))[0]
            self.assertEqual(r["reason_code"], code, payload)
        r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, self.rid, "prod.anything", 1, {"data": {}})]))[0]
        self.assertEqual(r["reason_code"], "unknown_item")
        r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes", "data": {}})]))[0]
        self.assertEqual(r["reason_code"], "malformed")                     # a Morning answer never takes the Production shape
        for retired in ("prod.detained_decision", "prod.confirm_count", "prod.shift"):
            self.assertEqual(self.p(retired, 1, {"x": 1})["reason_code"], "unknown_item")

    def test_count(self):
        self.ok("prod.count", 104, {"line": 1, "species": "Sheep", "head": 0})
        self.ok("prod.count", 102, {"line": 1, "species": "Calves", "head": 3})       # a species not set up on the line is accepted
        self.ok("prod.count", 101, {**CATTLE, "head": 100000})
        self.ok("prod.count", 101, {**CATTLE, "head": 12.0})                            # a JSON number written 12.0
        for data, slot, code in (({"line": 1, "species": "Unicorn", "head": 1}, 101, "bad_answer"),
                                 ({"line": 2, "species": "Cattle", "head": 1}, 201, "bad_answer"),      # no line 2
                                 ({**CATTLE, "head": 1}, 102, "bad_slot"), ({**CATTLE, "head": 1}, 1, "bad_slot"),
                                 ({**CATTLE, "head": -1}, 101, "malformed"), ({**CATTLE, "head": 100001}, 101, "malformed"),
                                 ({**CATTLE, "head": "12"}, 101, "malformed"), ({**CATTLE, "head": 12.5}, 101, "malformed"),
                                 ({**CATTLE, "head": True}, 101, "malformed"), ({**CATTLE}, 101, "malformed"),
                                 ({**CATTLE, "head": 1, "units": 1}, 101, "malformed"), ({"line": "1", "species": "Cattle", "head": 1}, 101, "malformed")):
            with self.subTest(data=data, slot=slot):
                self.refused("prod.count", slot, data, code)

    def test_line_slots_run_to_2000_and_rows_stay_1_to_500(self):
        """Orchestrator, 29 Nov 2026: prod.count and prod.scheduled_check use line*100 + index, so line 5 and up gives 501 and more."""
        for n in range(2, 6):
            SlaughterLine.objects.create(abattoir=self.ab_a, name=f"Line {n}", species=["Cattle"])
        self.ok("prod.count", 501, {"line": 5, "species": "Cattle", "head": 3})
        self.ok("prod.count", 506, {"line": 5, "species": "Pigs (porkers)", "head": 4})
        self.tier("medium")
        self.ok("prod.scheduled_check", 504, {"line": 5, "check": "bone2", "ok": "yes", "value": 3})
        self.refused("prod.count", 2001, {"line": 20, "species": "Cattle", "head": 1}, "bad_slot")
        self.refused("prod.count", 1901, {"line": 19, "species": "Cattle", "head": 1}, "bad_answer")       # no line 19 at this abattoir
        self.refused("prod.carcass_condemnation", 501, {"line": 5, "species": "Cattle", "none": True}, "bad_slot")
        self.ok("prod.post_mortem_done", 5, {"line": 5, "answer": "yes"})
        self.assertEqual([ln["line"] for ln in self.prod()["lines"]], [1, 2, 3, 4, 5])

    def test_condemnations(self):
        self.ok("prod.carcass_condemnation", 1, {**CATTLE, "condition": "Other", "number": 1})
        self.ok("prod.carcass_condemnation", 500, {**CATTLE, "none": True})
        self.ok("prod.offal_condemnation", 2, {**CATTLE, "item": "Livers", "condition": "Fascioliasis", "number": 5})
        for key, slot, data, code in (
                ("prod.carcass_condemnation", 2, {**CATTLE, "condition": "Measles", "number": 1}, "bad_answer"),
                ("prod.carcass_condemnation", 2, {**CATTLE, "condition": "Abscessation", "number": 0}, "malformed"),
                ("prod.carcass_condemnation", 2, {**CATTLE, "condition": "Abscessation", "number": 1.5}, "malformed"),
                ("prod.carcass_condemnation", 2, {**CATTLE, "none": False}, "malformed"),
                ("prod.carcass_condemnation", 2, {**CATTLE, "none": True, "condition": "Abscessation"}, "malformed"),
                ("prod.carcass_condemnation", 2, {**CATTLE, "condition": "Abscessation", "number": 1, "notifiable": "suspected"}, "malformed"),
                ("prod.carcass_condemnation", 0, {**CATTLE, "none": True}, "bad_slot"),
                ("prod.carcass_condemnation", 501, {**CATTLE, "none": True}, "bad_slot"),
                ("prod.carcass_condemnation", 2, {"line": 3, "species": "Cattle", "none": True}, "bad_answer"),
                ("prod.offal_condemnation", 3, {**CATTLE, "item": "Feet", "condition": "Abscessation", "number": 1}, "bad_answer"),
                ("prod.offal_condemnation", 3, {**CATTLE, "condition": "Abscessation", "number": 1}, "malformed"),
                ("prod.offal_condemnation", 3, {**CATTLE, "item": "Livers", "condition": "Nope", "number": 1}, "bad_answer")):
            with self.subTest(key=key, data=data):
                self.refused(key, slot, data, code)

    def test_post_mortem_question(self):
        self.ok("prod.post_mortem_done", 1, {"line": 1, "answer": "no"})
        self.refused("prod.post_mortem_done", 2, {"line": 1, "answer": "yes"}, "bad_slot")     # the row is the line
        self.refused("prod.post_mortem_done", 1, {"line": 1, "answer": "maybe"}, "bad_answer")
        self.refused("prod.post_mortem_done", 1, {"answer": "yes"}, "malformed")

    def test_scheduled_checks_follow_the_tier(self):
        self.refused("prod.scheduled_check", 101, {"line": 1, "check": "ster1", "ok": "yes", "value": 84}, "bad_answer")   # Low: no checks
        self.tier("medium")
        self.ok("prod.scheduled_check", 101, {"line": 1, "check": "ster1", "ok": "yes", "value": 84.5})
        self.ok("prod.scheduled_check", 103, {"line": 1, "check": "ster2", "ok": "no", "value": None})
        self.ok("prod.scheduled_check", 102, {"line": 1, "check": "bone1", "ok": "yes"})
        for slot, data, code in ((103, {"line": 1, "check": "ster1", "ok": "yes"}, "bad_slot"),
                                 (103, {"line": 1, "check": "thermo", "ok": "yes"}, "bad_answer"),           # a High check
                                 (101, {"line": 1, "check": "ster1", "ok": "yes", "value": 84.123}, "too_many_decimals"),
                                 (101, {"line": 1, "check": "ster1", "ok": "maybe"}, "bad_answer"),
                                 (101, {"line": 1, "check": "ster1", "ok": "yes", "value": "84"}, "malformed")):
            with self.subTest(data=data):
                self.refused("prod.scheduled_check", slot, data, code)
        self.tier("high")
        self.ok("prod.scheduled_check", 103, {"line": 1, "check": "thermo", "ok": "yes", "value": -12})

    def test_stun_to_bleed(self):
        self.ok("prod.stun_to_bleed", 1, {"species": "Cattle", "seconds": 600, "source": "typed"})
        self.ok("prod.stun_to_bleed", 2, {"species": "Sheep", "seconds": 0.01, "source": "timer"})
        for data, code in (({"species": "Cattle", "seconds": 0, "source": "timer"}, "malformed"),
                           ({"species": "Cattle", "seconds": 600.01, "source": "timer"}, "malformed"),
                           ({"species": "Cattle", "seconds": 45.123, "source": "timer"}, "too_many_decimals"),
                           ({"species": "Cattle", "seconds": "45", "source": "timer"}, "malformed"),
                           ({"species": "Cattle", "seconds": 45, "source": "guess"}, "bad_answer"),
                           ({"species": "Dog", "seconds": 45, "source": "timer"}, "bad_answer")):
            with self.subTest(data=data):
                self.refused("prod.stun_to_bleed", 3, data, code)

    def test_bleeding(self):
        self.ok("prod.bleeding", 1, {"species": "Goats", "value": 120, "unit": "minutes"})
        for data, code in (({"species": "Cattle", "value": 9, "unit": "seconds"}, "bad_answer"),
                           ({"species": "Cattle", "value": 0, "unit": "minutes"}, "malformed"),
                           ({"species": "Cattle", "value": 120.01, "unit": "minutes"}, "malformed"),
                           ({"species": "Cattle", "value": 7.255, "unit": "minutes"}, "too_many_decimals")):
            with self.subTest(data=data):
                self.refused("prod.bleeding", 2, data, code)

    def test_detained_text_limits(self):
        self.ok("prod.detained", 1, {"carcass_no": "x" * 40, "species": "Cattle", "reason": "y" * 4000})
        for data, code in (({"carcass_no": "112", "species": "Cattle", "reason": "  "}, "reasons_required"),
                           ({"carcass_no": " ", "species": "Cattle", "reason": "Lesions (test)"}, "malformed"),
                           ({"carcass_no": "x" * 41, "species": "Cattle", "reason": "Lesions (test)"}, "malformed"),
                           ({"carcass_no": "112", "species": "Cattle", "reason": "y" * 4001}, "malformed"),
                           ({"carcass_no": 112, "species": "Cattle", "reason": "Lesions (test)"}, "malformed"),
                           ({"carcass_no": "112", "species": "Cows", "reason": "Lesions (test)"}, "bad_answer")):
            with self.subTest(data=str(data)[:60]):
                self.refused("prod.detained", 2, data, code)
        e = Entry.objects.get(item_key="prod.detained")
        self.assertEqual(e.value_text, "x" * 40)                            # the carcass number, as vet.py reads it

    def test_notifiable_and_complete(self):
        self.ok("prod.notifiable", 1, {"status": "none"})
        self.refused("prod.notifiable", 2, {"status": "none", "disease": ""}, "bad_slot")
        self.refused("prod.notifiable", 1, {"status": "maybe", "disease": ""}, "bad_answer")
        self.refused("prod.notifiable", 1, {"status": "suspected", "disease": "x" * 101}, "malformed")
        self.refused("prod.complete", 1, {"done": False}, "malformed")
        self.refused("prod.complete", 2, {"done": True}, "bad_slot")
        self.ok("prod.complete", 1, {"done": True})
        self.assertIsNotNone(self.prod()["complete"])
        self.ok("prod.complete", 1, None)                                   # undo
        self.assertIsNone(self.prod()["complete"])


# ---------------- flags never refuse ----------------
class FlagTests(ProductionCase):
    def test_stun_over_the_limit_is_flagged_never_refused(self):
        r = self.ok("prod.stun_to_bleed", 1, {"species": "Cattle", "seconds": 60.01, "source": "timer"})
        self.assertEqual((r["flags"], r["warnings"]), (["over_limit"], ["over_limit"]))
        self.assertEqual(self.ok("prod.stun_to_bleed", 2, {"species": "Cattle", "seconds": 60, "source": "typed"})["flags"], [])
        st = self.prod()
        self.assertEqual([x["flags"] for x in st["stun_to_bleed"]], [["over_limit"], []])

    def test_bleeding_below_the_minimum_is_flagged_and_goats_have_no_limit(self):
        for sp, v, flagged in (("Cattle", 7.99, True), ("Cattle", 8, False), ("Horses", 7, True), ("Calves", 5.5, True), ("Sheep", 6, False),
                               ("Pigs (porkers)", 5.99, True), ("Goats", 0.5, False)):
            with self.subTest(sp=sp, v=v):
                r = self.ok("prod.bleeding", 1, {"species": sp, "value": v, "unit": "minutes"})
                self.assertEqual(r["flags"], ["below_minimum"] if flagged else [])
        self.assertIsNone(self.prod()["bleeding"][0]["limit"])             # the last sample (goats): no limit

    def test_more_carcasses_condemned_than_slaughtered_is_flagged(self):
        r = self.ok("prod.carcass_condemnation", 1, {**CATTLE, "condition": "Abscessation", "number": 3})
        self.assertEqual(r["flags"], ["condemned_more_than_slaughtered"])    # no count yet: more than 0
        self.assertEqual(self.ok("prod.count", 101, {**CATTLE, "head": 2})["flags"], ["condemned_more_than_slaughtered"])
        self.assertEqual(self.prod()["lines"][0]["species"][0]["flags"], ["condemned_more_than_slaughtered"])
        self.assertEqual(self.ok("prod.count", 101, {**CATTLE, "head": 5})["flags"], [])
        self.assertEqual(self.ok("prod.offal_condemnation", 1, {**CATTLE, "item": "Livers", "condition": "Abscessation", "number": 50})["flags"], [])
        self.assertEqual(self.ok("prod.count", 101, None)["flags"], ["condemned_more_than_slaughtered"])    # the count removed
        self.assertEqual(self.ok("prod.carcass_condemnation", 1, None)["flags"], [])                        # and the condemnation


# ---------------- refusals: the lock, then the closed day ----------------
class LockAndCloseTests(ProductionCase):
    decided = False

    def test_no_decision_is_a_warning_and_may_not_commence_refuses_every_kind(self):
        self.assertEqual(self.p("prod.count")["warnings"], ["no_decision"])
        self.decide("not", "Sterilizer failed (test)")
        for key in sorted(PROD_VALID):
            with self.subTest(key=key):
                self.assertEqual(self.p(key)["reason_code"], "instruction_active")

    def test_after_the_day_is_closed_every_production_kind_is_refused(self):
        self.decide("may")
        self.ok("prod.detained")
        self.close()
        n = Entry.objects.filter(part="production").count()
        for key in sorted(PROD_VALID):
            with self.subTest(key=key):
                self.assertEqual(self.p(key)["reason_code"], "record_closed")
                self.assertEqual(self.p(key, data=None)["reason_code"], "record_closed")    # a removal too
        self.assertEqual(Entry.objects.filter(part="production").count(), n)

    def test_the_database_refuses_production_after_the_close_on_its_own(self):
        self.decide("may")
        self.close()
        with self.assertRaisesRegex(DatabaseError, "the day is closed"):
            raw_sql("INSERT INTO ledger_entry (entry_id, message_id, record_id, part, item_key, slot, value_json, author_id, entered_at, status)"
                    " VALUES (gen_random_uuid(), %s, %s, 'production', 'prod.count', 101, '{\"line\": 1, \"species\": \"Cattle\", \"head\": 3}',"
                    " %s, now(), 'applied')", (self.receipt().pk, self.rid, self.insp1.pk))

    def test_the_lock_is_checked_before_the_close(self):
        self.decide("may")
        self.close()
        self.assertEqual(self.send("decision.record", {"verdict": "not", "reasons": "Stunner failed (test)"})[0]["outcome"], "accepted")
        self.assertEqual(self.p("prod.count")["reason_code"], "instruction_active")

    def test_the_vets_lines_still_flow_in_after_the_close(self):
        """R30: the vet's decision is not a Production entry: never refused by the closed day."""
        vet = person("vet-p", [("veterinarian", "abattoir", "INV-A")])
        self.decide("may")
        det = self.ok("prod.detained")["entry_id"]
        self.close()
        r = self.send("vet.marked", {"detention_entry_id": det, "vet_id": str(vet.pk), "outcome": "passed", "paper_signed": True})[0]
        self.assertEqual(r["outcome"], "accepted", r)


# ---------------- the notifiable-disease alert ----------------
class NotifiableTests(ProductionCase):
    def alerts(self):
        return Alert.objects.filter(record_id=self.rid, alert_type="notifiable_disease").order_by("created_at")

    def test_prod_notifiable_raises_the_same_alert_as_the_morning(self):
        self.ok("prod.notifiable", 1, {"status": "none", "disease": ""})
        self.assertEqual(self.alerts().count(), 0)
        self.ok("prod.notifiable", 1, {"status": "suspected", "disease": "Tuberculosis"})
        a = self.alerts().get()
        self.assertIn("Notifiable disease SUSPECTED (Tuberculosis)", a.summary)
        self.assertTrue(AlertDelivery.objects.filter(alert=a).exists())
        self.ok("prod.notifiable", 1, {"status": "confirmed", "disease": "Tuberculosis"})
        self.assertEqual(self.alerts().filter(joined_to__isnull=True).count(), 2)      # the second e-mail when confirmed (alerts/0004)
        self.assertTrue(self.prod()["notifiable"]["raised"])

    def test_a_carcass_condemnation_on_the_trigger_list_raises_the_alert(self):
        self.ok("prod.carcass_condemnation", 1, {**CATTLE, "condition": "Abscessation", "number": 1})
        self.ok("prod.offal_condemnation", 1, {**CATTLE, "item": "Lungs", "condition": "Tuberculosis", "number": 1})   # offal: not in the spec
        self.assertEqual(self.alerts().count(), 0)
        self.ok("prod.carcass_condemnation", 2, {**CATTLE, "condition": "Tuberculosis", "number": 2})
        a = self.alerts().get()
        self.assertEqual(a.disease, "Tuberculosis")
        self.assertIn("SUSPECTED (Tuberculosis)", a.summary)
        e = Entry.objects.filter(item_key="prod.carcass_condemnation", slot=2).get()
        self.assertEqual(e.value_json["notifiable"], "suspected")           # set by the server
        self.ok("prod.carcass_condemnation", 3, {"line": 1, "species": "Sheep", "condition": "Tuberculosis", "number": 1})
        self.assertEqual(self.alerts().filter(joined_to__isnull=True).count(), 1)      # the same disease again: joined, no second e-mail
        self.ok("prod.carcass_condemnation", 4, {**CATTLE, "condition": "Brucellosis", "number": 1})
        self.assertEqual(self.alerts().filter(joined_to__isnull=True).count(), 2)
        p = self.prod()["notifiable"]
        self.assertEqual((p["raised"], len(p["from_condemnations"])), (True, 3))
        self.client.force_login(self.rm.user)
        seen = self.client.get("/api/v1/manager/alerts").json()["alerts"]
        self.assertTrue(all(x["disease_status"] == "suspected" for x in seen if x["alert_type"] == "notifiable_disease"))


# ---------------- prod.detained and the vet ----------------
class DetainedTests(ProductionCase):
    def test_detained_rows_with_the_vets_decision(self):
        vet = person("vet-q", [("veterinarian", "abattoir", "INV-A")])
        det = self.ok("prod.detained", 1, {"carcass_no": "112", "species": "Cattle", "reason": "Lesions (test)"})["entry_id"]
        self.ok("prod.detained", 2, {"carcass_no": "113", "species": "Sheep", "reason": "Abscess (test)"})
        st = self.state()
        self.assertEqual([(d["carcass"], d["species"]) for d in st["vet_detentions"]], [("112", "Cattle"), ("113", "Sheep")])
        self.assertEqual((st["production"]["detained"]["open"], st["production"]["detained"]["decided"]), (2, 0))
        r = self.send("vet.marked", {"detention_entry_id": det, "vet_id": str(vet.pk), "outcome": "condemned", "paper_signed": True})[0]
        self.assertEqual(r["outcome"], "accepted", r)
        p = self.prod()["detained"]
        self.assertEqual((p["open"], p["decided"], p["items"][0]["decision"]), (1, 1, "Condemned"))
        v = self.state()["vet_detentions"][0]                               # as vet.py gives it: slot, entry_id, the current decision
        self.assertEqual((v["slot"], v["entry_id"], v["current"]["outcome"], v["current"]["mode"]), (1, det, "condemned", "inspector_for_vet"))
        removal = self.ok("prod.detained", 2, None)["entry_id"]            # the latest per row wins: a removed row leaves the list
        self.assertEqual([d["carcass"] for d in self.state()["vet_detentions"]], ["112"])
        r = self.send("vet.marked", {"detention_entry_id": removal, "vet_id": str(vet.pk), "outcome": "passed", "paper_signed": True})[0]
        self.assertEqual(r["reason_code"], "not_a_detention")


# ---------------- the record's Production summary ----------------
class SummaryTests(ProductionCase):
    def fill(self):
        self.ok("prod.count", 101, {**CATTLE, "head": 120})
        self.ok("prod.count", 104, {"line": 1, "species": "Sheep", "head": 60})
        self.ok("prod.carcass_condemnation", 1, {**CATTLE, "condition": "Abscessation", "number": 2})
        self.ok("prod.carcass_condemnation", 2, {"line": 1, "species": "Sheep", "none": True})
        self.ok("prod.offal_condemnation", 1, {**CATTLE, "item": "Livers", "condition": "Fascioliasis", "number": 5})
        self.ok("prod.post_mortem_done", 1, {"line": 1, "answer": "yes"})
        self.ok("prod.stun_to_bleed", 1, {"species": "Cattle", "seconds": 45.2, "source": "timer"})
        self.ok("prod.stun_to_bleed", 2, {"species": "Cattle", "seconds": 75, "source": "typed"})
        self.ok("prod.bleeding", 1, {"species": "Cattle", "value": 7.5, "unit": "minutes"})
        self.ok("prod.detained", 1, {"carcass_no": "112", "species": "Cattle", "reason": "Lesions in the liver (test)"})
        self.ok("prod.notifiable", 1, {"status": "none", "disease": ""})

    def test_the_summary_per_line_and_species(self):
        self.assertEqual(self.prod()["state"], "not_started")
        self.fill()
        p = self.prod()
        self.assertEqual((p["definition"], p["tier"], p["state"]), ({"code": "RM-PRODUCTION", "version_no": 1}, "low", "in_progress"))
        line = p["lines"][0]
        self.assertEqual((line["line"], line["name"], line["post_mortem_done"], line["checks"]), (1, "Line 1", "yes", []))
        cattle, sheep = line["species"]
        self.assertEqual((cattle["species"], cattle["head"], cattle["units"], cattle["carcass"]["total"], cattle["offal"]["total"]),
                         ("Cattle", 120, 120, 2, 5))
        self.assertEqual(cattle["carcass"]["rows"], [{"slot": 1, "condition": "Abscessation", "number": 2, "notifiable": False}])
        self.assertEqual(cattle["offal"]["rows"], [{"slot": 1, "item": "Livers", "condition": "Fascioliasis", "number": 5}])
        self.assertEqual((sheep["head"], sheep["units"], sheep["carcass"]["none"], sheep["has_entries"]), (60, 10, True, True))
        # the row of "No carcasses condemned today", so a second phone can show it and undo it (orchestrator, 29 Nov 2026)
        self.assertEqual((sheep["carcass"]["none_slot"], sheep["offal"]["none_slot"], cattle["carcass"]["none_slot"]), (2, None, None))
        self.assertEqual(line["units"], 130)
        self.assertEqual(p["totals"]["by_species"], [{"species": "Cattle", "head": 120, "units": 120, "carcass": 2, "offal": 5},
                                                     {"species": "Sheep", "head": 60, "units": 10, "carcass": 0, "offal": 0}])
        self.assertEqual((p["totals"]["units"], p["totals"]["carcass"], p["totals"]["offal"]), (130, 2, 5))
        self.assertEqual([x["flags"] for x in p["stun_to_bleed"]], [[], ["over_limit"]])
        self.assertEqual((p["bleeding"][0]["limit"], p["bleeding"][0]["flags"]), (8, ["below_minimum"]))
        self.assertEqual((p["detained"]["open"], p["detained"]["decided"], p["detained"]["items"][0]["carcass_no"]), (1, 0, "112"))
        self.assertEqual((p["notifiable"]["answer"]["status"], p["notifiable"]["raised"]), ("none", False))
        self.assertEqual((p["flags_count"], p["issues"], p["complete"]), (2, [], None))
        # every current row as the phone sent it, so another phone can merge it (orchestrator, 29 Nov 2026)
        vals = {(v["item_key"], v["slot"]): v["data"] for v in p["values"]}
        self.assertEqual(len(vals), 11)
        self.assertEqual(vals[("prod.count", 101)], {"line": 1, "species": "Cattle", "head": 120})
        self.assertEqual(vals[("prod.carcass_condemnation", 2)], {"line": 1, "species": "Sheep", "none": True})
        self.assertEqual(vals[("prod.stun_to_bleed", 2)], {"species": "Cattle", "seconds": 75, "source": "typed"})
        self.ok("prod.stun_to_bleed", 2, None)                               # a removed row is absent
        self.ok("prod.carcass_condemnation", 3, {**CATTLE, "condition": "Tuberculosis", "number": 1})
        vals = {(v["item_key"], v["slot"]): v["data"] for v in self.prod()["values"]}
        self.assertNotIn(("prod.stun_to_bleed", 2), vals)
        self.assertEqual(vals[("prod.carcass_condemnation", 3)], {**CATTLE, "condition": "Tuberculosis", "number": 1})   # no server mark
        self.ok("prod.complete", 1, {"done": True})
        p = self.prod()
        self.assertEqual((p["state"], p["complete"]["by"]), ("done", "insp1 (invented)"))
        self.assertRegex(p["complete"]["at"], r"T\d\d:\d\d")
        self.decide("not", "Line stopped (test)")
        self.assertEqual(self.prod()["state"], "locked")

    def test_the_open_issues_as_the_design(self):
        nothing = ["Nothing recorded yet: enter the slaughter count for at least one line. (\"None condemned\" is recorded when you tap it.)"]
        self.assertEqual(self.prod()["issues"], nothing)
        self.ok("prod.count", 104, {"line": 1, "species": "Sheep", "head": 0})        # a 0 is not something entered (the design)
        self.assertEqual(self.prod()["issues"], nothing)
        self.ok("prod.carcass_condemnation", 1, {**CATTLE, "none": True})
        self.assertEqual(self.prod()["issues"], ["Line 1: enter the slaughter count. \"None condemned today\" is already recorded.",
                                                 "Line 1: answer the post-mortem question."])
        self.ok("prod.count", 101, {**CATTLE, "head": 3})
        self.ok("prod.carcass_condemnation", 1, {**CATTLE, "condition": "Abscessation", "number": 5})
        self.ok("prod.offal_condemnation", 1, {"line": 1, "species": "Sheep", "item": "Livers", "condition": "Fascioliasis", "number": 2})
        self.assertEqual(self.prod()["issues"], ["Line 1 · Cattle: more whole carcasses condemned (5) than slaughtered (3).",
                                                 "Line 1 · Sheep: condemnations recorded but no sheep slaughtered.",
                                                 "Line 1: answer the post-mortem question."])
        self.ok("prod.post_mortem_done", 1, {"line": 1, "answer": "yes"})
        self.tier("medium")
        self.assertIn("Line 1: answer the checks that are due.", self.prod()["issues"])
        self.assertNotIn("Line 1: answer the post-mortem question.", self.prod()["issues"])
        for i, c in enumerate(("ster1", "bone1", "ster2", "bone2"), start=1):
            self.ok("prod.scheduled_check", 100 + i, {"line": 1, "check": c, "ok": "yes", "value": 85})
        self.assertNotIn("Line 1: answer the checks that are due.", self.prod()["issues"])

    def test_the_manager_day_list_carries_the_production_state(self):
        self.fill()
        self.client.force_login(self.rm.user)
        row = next(x for x in self.client.get("/api/v1/manager/today").json()["records"] if x["record_id"] == self.rid)
        p = row["production"]
        self.assertEqual((p["state"], p["head_by_species"], p["units"], p["carcass_condemned"], p["offal_condemned"]),
                         ("in_progress", {"Cattle": 120, "Sheep": 60}, 130, 2, 5))
        self.assertEqual((p["flags_count"], p["detained_open"], p["notifiable_raised"], p["issues_count"]), (2, 1, False, 0))
        st = self.client.get(f"/api/v1/records/{self.rid}/state").json()          # the whole summary in the record's state
        self.assertEqual(st["production"]["totals"]["units"], 130)


# ---------------- every Production line in plain words (the website ledger) ----------------
class WordsTests(ProductionCase):
    def test_every_production_line_in_words(self):
        self.tier("medium")
        self.ok("prod.count", 101, {**CATTLE, "head": 1200})
        self.ok("prod.count", 104, {"line": 1, "species": "Sheep", "head": 60})
        self.ok("prod.carcass_condemnation", 1, {**CATTLE, "condition": "Abscessation", "number": 2})
        self.ok("prod.carcass_condemnation", 2, {**CATTLE, "condition": "Tuberculosis", "number": 1})
        self.ok("prod.carcass_condemnation", 3, {"line": 1, "species": "Sheep", "none": True})
        self.ok("prod.offal_condemnation", 1, {**CATTLE, "item": "Livers", "condition": "Fascioliasis", "number": 5})
        self.ok("prod.offal_condemnation", 2, {"line": 1, "species": "Sheep", "none": True})
        self.ok("prod.post_mortem_done", 1, {"line": 1, "answer": "yes"})
        self.ok("prod.scheduled_check", 101, {"line": 1, "check": "ster1", "ok": "yes", "value": 84.5})
        self.ok("prod.scheduled_check", 102, {"line": 1, "check": "bone1", "ok": "no", "value": None})
        self.ok("prod.stun_to_bleed", 1, {"species": "Cattle", "seconds": 75, "source": "timer"})
        self.ok("prod.stun_to_bleed", 2, {"species": "Pigs (porkers)", "seconds": 45.2, "source": "typed"})
        self.ok("prod.bleeding", 1, {"species": "Cattle", "value": 7.5, "unit": "minutes"})
        self.ok("prod.bleeding", 2, {"species": "Goats", "value": 3, "unit": "minutes"})
        self.ok("prod.detained", 1, {"carcass_no": "112", "species": "Cattle", "reason": "lesions in the liver (test)"})
        self.ok("prod.notifiable", 1, {"status": "suspected", "disease": "Tuberculosis"})
        self.ok("prod.complete", 1, {"done": True})
        self.ok("prod.complete", 1, None)
        self.ok("prod.count", 104, None)
        self.ok("prod.carcass_condemnation", 1, None)
        self.client.force_login(self.rm.user)
        texts = [e["text"] for e in self.client.get(f"/api/v1/records/{self.rid}/ledger").json()["events"] if e["event_type"] == "entry"]
        want = ["Slaughtered · Line 1 · Cattle: 1 200 (1 200 units)", "Slaughtered · Line 1 · Sheep: 60 (10 units)",
                "Whole carcasses condemned · Line 1 · Cattle: 2 × Abscessation",
                "Whole carcasses condemned · Line 1 · Cattle: 1 × Tuberculosis (notifiable disease: the alert is raised)",
                "Whole carcasses condemned · Line 1 · Sheep: No carcasses condemned today",
                "Offal condemned · Line 1 · Cattle: 5 × Livers · Fascioliasis", "Offal condemned · Line 1 · Sheep: No offal condemned today",
                "Post-mortem inspection done on all carcasses · Line 1: Yes",
                "Sterilizer 82 °C or more (08:00) · Line 1: OK, 84,5 °C", "Deep-bone temperature (08:00) · Line 1: Not OK",
                "Stun-to-bleed time · Cattle: 75,00 s (stopwatch): OVER the limit of 60 s", "Stun-to-bleed time · Pigs: 45,20 s (typed): OK",
                "Bleeding time · Cattle: 7,5 minutes: BELOW 8 minutes: flagged", "Bleeding time · Goats: 3 minutes: no limit set",
                "Detained for the vet: carcass 112 · Cattle: lesions in the liver (test)",
                "Notifiable disease (Production): Suspected: Tuberculosis", "Production complete: Yes", "Production complete: undone",
                "Slaughtered · Line 1 · Sheep: removed", "Whole carcasses condemned, row 1: removed"]
        for w in want:
            self.assertIn(w, texts)
        self.assertFalse([t for t in texts if t is None])                   # every entry line has its words
