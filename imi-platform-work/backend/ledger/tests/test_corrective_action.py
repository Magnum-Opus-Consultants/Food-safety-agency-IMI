"""Form v2 (addendum 08 3.3, Steriliser Checklist B002 V3): corrective action on an OUT reading (R21) and the inspector's sign-off
after it is done, with an optional re-check reading (R22).

The corrective action and the sign-off never change the morning reading or the decision (not in the fingerprint), are allowed after
the close and under 'may NOT commence', and a failed reading with no signed-off action shows as 'corrective action open'."""
import base64
import copy
import json
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError, transaction

from formdefs.loader import load_form_file, publish
from ledger.models import CaSignoff, CorrectiveAction

from .helpers import entry_msg, now_sa, open_msg, raw_sql, record_id_for, results, sync
from .test_decisions import MorningCase

SIG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()
V2_FILE = Path(settings.BASE_DIR) / "formdefs" / "data" / "RM-MORNING-v2.json"
V2_BASE = json.loads((Path(settings.BASE_DIR).parent / "shared" / "rules-vectors.json").read_text(encoding="utf-8"))["v2"]["base_day"]["values"]


class CaCase(MorningCase):
    """A v2 day at abattoir A with sterilizer 3 OUT (80 against 82)."""

    def setUp(self):
        super().setUp()                                   # makes the world and a v1 day (used by the v1 test below)
        self.v1_rid = self.rid
        self.v2 = publish(load_form_file(V2_FILE))
        self.rid = record_id_for(self.ab_a, now_sa().date(), "Shift CA")
        results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift CA", form_version=self.v2.pk)]))
        vals = copy.deepcopy(V2_BASE)
        vals["pre.ster#3"] = {"number": "3", "value": "80"}
        msgs = [entry_msg(self, self.rid, k.rpartition("#")[0], int(k.rpartition("#")[2]), v, form_version=self.v2.pk) for k, v in vals.items()]
        for i in range(0, len(msgs), 20):
            assert all(r["outcome"] == "accepted" for r in results(sync(self, self.insp1, self.dev1, msgs[i:i + 20])))
        self.form_v1 = self.v1
        self.v1 = self.v2                                 # MorningCase.send stamps this form version

    def ca(self, item="pre.ster", slot=3, action="Element replaced (test)", person="Maintenance, J. (abattoir, invented)", who=None, dev=None):
        return self.send("ca.record", {"item_key": item, "slot": slot, "action": action, "person_responsible": person}, who=who, dev=dev)

    def signoff(self, ca_message_id, recheck=None, who=None, dev=None):
        p = {"ca_message_id": ca_message_id}
        if recheck is not None:
            p["recheck_value"] = recheck
        return self.send("ca.signoff", p, who=who, dev=dev)[0]


class CorrectiveActionTests(CaCase):
    def test_a_corrective_action_on_an_out_reading_then_its_sign_off_with_a_recheck(self):
        st0 = self.state()
        self.assertEqual(st0["ca_open"], 1)
        r, m = self.ca()
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(self.state()["ca_open"], 1)                  # open until it is signed
        s = self.signoff(m["message_id"], recheck="83")
        self.assertEqual(s["outcome"], "accepted", s)
        self.assertEqual(s["recheck_result"], "ok")
        st = self.state()
        self.assertEqual(st["ca_open"], 0)
        ca = st["corrective_actions"]["pre.ster#3"]
        self.assertEqual((ca["action"], ca["signed"]["recheck_value"], ca["signed"]["recheck_result"]), ("Element replaced (test)", "83", "ok"))
        self.assertIn("Sterilizer 3: 80 °C is below 82 °C", st["fails"])            # the failure stays as found
        self.assertEqual((st["facts_hash"], st["values"]["pre.ster#3"]["value"]), (st0["facts_hash"], "80"))   # never in the facts
        self.client.force_login(self.rm.user)
        row = next(x for x in self.client.get("/api/v1/manager/today").json()["records"] if x["record_id"] == self.rid)
        self.assertEqual(row["ca_open"], 0)

    def test_a_corrective_action_does_not_put_a_may_out_of_date(self):
        self.assertEqual(self.decide("may", "Sterilizer 3 being fixed (test)")["outcome"], "accepted")
        r, m = self.ca()
        self.signoff(m["message_id"], recheck="84")
        st = self.state()
        self.assertEqual((st["out_of_date"], st["morning_state"]), (False, "decided_may"))   # R12: not stale

    def test_only_on_a_reading_the_server_judged_out(self):
        self.assertEqual(self.ca(slot=2)[0]["reason_code"], "ca_not_applicable")          # 84: OK
        self.assertEqual(self.ca(slot=9)[0]["reason_code"], "ca_not_applicable")          # nothing there
        self.assertEqual(self.ca(item="pre.facility", slot=1)[0]["reason_code"], "ca_not_applicable")

    def test_action_and_person_responsible_are_required(self):
        self.assertEqual(self.ca(action="  ")[0]["reason_code"], "ca_missing")
        self.assertEqual(self.ca(person="")[0]["reason_code"], "ca_missing")

    def test_sign_off_needs_a_corrective_action_and_only_once(self):
        self.assertEqual(self.signoff("00000000-0000-4000-8000-000000000000")["reason_code"], "ca_missing")
        r, m = self.ca()
        self.assertEqual(self.signoff(m["message_id"])["outcome"], "accepted")
        self.assertEqual(self.signoff(m["message_id"])["reason_code"], "signoff_done")

    def test_a_low_recheck_stays_out_and_is_stored_beside_the_original(self):
        r, m = self.ca()
        s = self.signoff(m["message_id"], recheck="81")
        self.assertEqual((s["outcome"], s["recheck_result"]), ("accepted", "out"))
        self.assertEqual(self.signoff(self.ca(action="Second try (test)")[1]["message_id"], recheck="81.999")["reason_code"], "too_many_decimals")

    def test_allowed_under_may_not_commence_and_after_the_close(self):
        self.decide("not", "Sterilizer 3 (test)")
        r, m = self.ca()
        self.assertEqual(r["outcome"], "accepted", r)                  # R13: not Production capture
        self.resolve("Fixed (test)")
        self.decide("may", "Fixed (test)")
        st = self.state()
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": st["facts_hash"]})[0]["outcome"], "accepted")
        self.assertEqual(self.signoff(m["message_id"], recheck="85")["outcome"], "accepted")     # after the close (R18)
        self.assertEqual(self.state()["ca_open"], 0)

    def test_another_abattoirs_inspector_may_not_record_or_sign(self):
        r, m = self.ca()
        self.assertEqual(self.ca(who=self.insp3, dev=self.dev3)[0]["reason_code"], "wrong_abattoir")
        self.assertEqual(self.signoff(m["message_id"], who=self.insp3, dev=self.dev3)["reason_code"], "wrong_abattoir")

    def test_the_database_refuses_a_ca_on_an_ok_reading_a_signoff_by_an_outsider_and_any_change(self):
        ok_entry = raw_sql("SELECT e.entry_id FROM ledger_entry e JOIN ledger_reading r ON r.entry_id = e.entry_id WHERE e.record_id = %s AND r.result = 'ok' LIMIT 1", [self.rid])[0][0]
        with self.assertRaises(DatabaseError), transaction.atomic():
            CorrectiveAction.objects.create(message=self.receipt(), record_id=self.rid, entry_id=ok_entry, item_key="pre.ster", slot=2,
                                            action="x", person_responsible="y", recorded_by=self.insp1)
        r, m = self.ca()
        ca = CorrectiveAction.objects.get(message_id=m["message_id"])
        with self.assertRaises(DatabaseError), transaction.atomic():
            CaSignoff.objects.create(ca=ca, record_id=self.rid, message=self.receipt(), signed_by=self.insp3)
        with self.assertRaises(DatabaseError):
            raw_sql("UPDATE ledger_correctiveaction SET action = 'changed'")
        self.signoff(m["message_id"])
        self.assertEqual(raw_sql("SELECT count(*) FROM imi_verify_chain(%s)", [self.rid])[0][0], 0)
        types = [x[0] for x in raw_sql("SELECT event_type FROM ledger_ledgerevent WHERE record_id = %s", [self.rid])]
        self.assertIn("corrective_action", types)
        self.assertIn("ca_signoff", types)

    def test_a_v1_day_has_no_corrective_action(self):
        self.rid, self.v1 = self.v1_rid, self.form_v1
        self.assertEqual(self.put("pre.ster", 2, {"number": "2", "value": "80"})["outcome"], "accepted")   # OUT on the v1 day
        r = self.send("ca.record", {"item_key": "pre.ster", "slot": 2, "action": "a", "person_responsible": "b"})[0]
        self.assertEqual(r["reason_code"], "ca_not_applicable")       # v1's form has no corrective action
