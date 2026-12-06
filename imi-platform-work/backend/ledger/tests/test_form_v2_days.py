"""Form v2 on the server (addendum 08): a day opened on v2 is judged by v2 (5 readings, facility, lot fields, hints, lot findings);
a day pinned to v1 stays under v1 even after v2 is published (it keeps its 2 readings and has no new items)."""
import copy
import json
from pathlib import Path

from django.conf import settings
from django.test import TestCase

from formdefs.loader import load_form_file, publish

from .helpers import entry_msg, make_world, now_sa, open_msg, record_id_for, results, sync

V2_FILE = Path(settings.BASE_DIR) / "formdefs" / "data" / "RM-MORNING-v2.json"
V2_BASE = json.loads((Path(settings.BASE_DIR).parent / "shared" / "rules-vectors.json").read_text(encoding="utf-8"))["v2"]["base_day"]["values"]


class FormV2DayCase(TestCase):
    def setUp(self):
        make_world(self)
        self.v1_rid = record_id_for(self.ab_a, now_sa().date(), "Shift v1")
        results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift v1")]))        # opened on v1 BEFORE v2 is published
        self.v2 = publish(load_form_file(V2_FILE))
        self.rid = record_id_for(self.ab_a, now_sa().date(), "Shift v2")
        r = results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift v2", form_version=self.v2.pk)]))[0]
        assert r["outcome"] == "accepted", r

    def put(self, key, slot, value, rid=None, fv=None):
        return results(sync(self, self.insp1, self.dev1, [entry_msg(self, rid or self.rid, key, slot, value, form_version=fv or self.v2.pk)]))[0]

    def fill_v2(self, overrides=None):
        vals = copy.deepcopy(V2_BASE)
        vals.update(overrides or {})
        msgs = []
        for k, v in vals.items():
            item, _, slot = k.rpartition("#")
            msgs.append(entry_msg(self, self.rid, item, int(slot), v, form_version=self.v2.pk))
        for i in range(0, len(msgs), 20):
            rs = results(sync(self, self.insp1, self.dev1, msgs[i:i + 20]))
            assert all(x["outcome"] == "accepted" for x in rs), rs

    def state(self, rid=None):
        self.client.force_login(self.insp1.user)
        return self.client.get(f"/api/v1/records/{rid or self.rid}/state").json()


class FormV2DayTests(FormV2DayCase):
    def test_a_full_v2_morning_is_complete_and_the_lot_fields_are_stored(self):
        self.fill_v2()
        st = self.state()
        self.assertTrue(st["complete"], st["missing"] + st["am_missing"])
        self.assertEqual(st["values"]["am.lot#1"]["species"], "Bovine")
        self.assertEqual((st["hints"], st["form_version_no"]), ([], 2))

    def test_four_sterilizer_readings_are_missing_one_on_v2(self):
        self.fill_v2({"pre.ster#5": {"number": "5", "value": ""}})
        self.assertIn("Sterilizer: at least 5 readings (4 so far)", self.state()["missing"])

    def test_hints_and_lot_findings_reach_the_state_the_manager_and_the_report(self):
        self.fill_v2({"pre.facility#1": {"answer": "no"}, "am.lot#1": {**V2_BASE["am.lot#1"], "permits": "no"}})
        st = self.state()
        self.assertEqual(st["hints"], ["Food-contact equipment or facility not cleaned (McAuley's list)"])
        self.assertIn("Lot / range Lot 1: permits / removal certificates not present", [f["text"] for f in st["findings"]])
        self.client.force_login(self.rm.user)
        row = next(r for r in self.client.get("/api/v1/manager/today").json()["records"] if r["record_id"] == self.rid)
        self.assertEqual(row["hints"], st["hints"])
        self.assertIn("Lot / range Lot 1: permits / removal certificates not present", row["findings"])

    def test_action_taken_is_required_before_may_but_a_stop_is_accepted(self):
        """Louis Q1 (14 Nov 2026), over the API: DOA 1 and no action taken: MAY refused, NOT accepted."""
        self.fill_v2({"am.lot#1": {**V2_BASE["am.lot#1"], "doa": "1", "fit": "11"}})
        st = self.state()
        self.assertIn("Lot / range Lot 1: write the action taken", st["am_missing"])
        may = {"verdict": "may", "reasons": "", "phone_facts_hash": st["facts_hash"]}
        m = {"message_id": __import__("uuid").uuid4().__str__(), "type": "decision.record", "record_id": self.rid,
             "entered_at": now_sa().isoformat(timespec="seconds"), "payload": may, "form_version_id": str(self.v2.pk)}
        self.assertEqual(results(sync(self, self.insp1, self.dev1, [m]))[0]["reason_code"], "decision_incomplete")
        m = {**m, "message_id": str(__import__("uuid").uuid4()), "payload": {"verdict": "not", "reasons": "DOA, vet called (test)"}}
        self.assertEqual(results(sync(self, self.insp1, self.dev1, [m]))[0]["outcome"], "accepted")

    def test_a_lot_answer_with_a_bad_permits_value_or_an_unknown_field_is_refused(self):
        self.assertEqual(self.put("am.lot", 1, {**V2_BASE["am.lot#1"], "permits": "maybe"})["reason_code"], "bad_answer")
        self.assertEqual(self.put("am.lot", 1, {**V2_BASE["am.lot#1"], "colour": "x"})["reason_code"], "malformed")


class FormV1DayStaysV1Tests(FormV2DayCase):
    def test_the_v1_day_keeps_v1_after_v2_is_published(self):
        st = self.state(self.v1_rid)
        self.assertEqual(st["form_version_no"], 1)
        self.assertEqual(self.put("pre.facility", 1, {"answer": "yes"}, rid=self.v1_rid, fv=self.v1.pk)["reason_code"], "unknown_item")
        r = self.put("am.lot", 1, {"lot": "L", "insp": "1", "doa": "0", "dip": "0", "em": "0", "fit": "1", "species": "Pig"}, rid=self.v1_rid, fv=self.v1.pk)
        self.assertEqual(r["reason_code"], "malformed")                              # a v1 lot has no species
        for s in (1, 2):
            self.put("pre.ster", s, {"number": str(s), "value": "85"}, rid=self.v1_rid, fv=self.v1.pk)
        self.assertNotIn("Sterilizer: at least 2 readings (2 so far)", self.state(self.v1_rid)["missing"])
        self.assertFalse(any("Sterilizer: at least" in m for m in self.state(self.v1_rid)["missing"]))

    def test_a_v2_message_for_the_v1_day_is_refused(self):
        r = self.put("pre.floor", 1, {"answer": "yes"}, rid=self.v1_rid, fv=self.v2.pk)
        self.assertEqual(r["reason_code"], "form_version_not_accepted")
