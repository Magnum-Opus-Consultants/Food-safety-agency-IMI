"""Item 14 (R18): the Morning close (finger signature), correction requests, approval by someone else, history, notification.

Louis agreed (12 Nov 2026): a "Close Morning" button with a finger signature, after which only a correction changes it;
a correction is approved by the assistant regional manager OR the regional manager, never by the requester."""
import base64
import uuid

from django.db import DatabaseError
from django.test import TestCase

from ledger.models import CorrectionOutcome, CorrectionRequest, DailyRecord, Entry, HistoryEntry, MorningClose, Notification
from ledger.state import current_values

from .helpers import entry_msg, raw_sql, results, sync
from .test_decisions import MorningCase

SIG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()


class CloseTests(MorningCase):
    def close(self, sig=SIG, fh=None):
        st = self.state()
        return self.send("morning.close", {"signature_png": sig, "facts_hash": fh or st["facts_hash"]})[0]

    def test_close_needs_a_current_decision_and_a_signature(self):
        self.assertEqual(self.close()["reason_code"], "no_decision")
        self.decide("may")
        self.assertEqual(self.close(sig="")["reason_code"], "signature_required")
        self.assertEqual(self.close(sig="data:text/html;base64,PHNjcmlwdD4=")["reason_code"], "signature_required")
        self.assertEqual(self.close(fh="0" * 64)["reason_code"], "decision_out_of_date")
        r = self.close()
        self.assertEqual(r["outcome"], "accepted", r)
        mc = MorningClose.objects.get()
        self.assertTrue(bytes(mc.signature_png).startswith(b"\x89PNG"))
        st = self.state()
        self.assertEqual((st["closed"], st["morning_state"]), (True, "decided_may"))
        self.assertRegex(st["closed_at"], r"T\d\d:\d\d")

    def test_a_closed_morning_refuses_direct_changes_by_the_program_and_the_database(self):
        self.decide("may")
        self.close()
        self.assertEqual(self.put("pre.floor", 1, {"answer": "no"})["reason_code"], "record_closed")
        self.assertEqual(self.decide("may")["reason_code"], "record_closed")
        # Codex r2 D: a stop (NOT) is no longer refused on a closed Morning (tests: test_codex_r2_d_stop_always_flows_in.py)
        self.assertEqual(self.close()["reason_code"], "record_closed")
        with self.assertRaisesRegex(DatabaseError, "closed"):
            raw_sql("INSERT INTO ledger_entry (entry_id, message_id, record_id, part, item_key, slot, answer, author_id, entered_at, status)"
                    " VALUES (gen_random_uuid(), %s, %s, 'morning', 'pre.floor', 1, 'no', %s, now(), 'applied')",
                    (self.receipt().pk, self.rid, self.insp1.pk))

    def test_non_conformances_still_work_after_the_morning_is_closed(self):
        self.decide("may")
        self.close()
        h = self.nc("Critical")["hold_id"]
        self.assertEqual(self.release(h)["outcome"], "accepted")

    def test_the_close_cannot_be_changed(self):
        self.decide("may")
        self.close()
        with self.assertRaisesRegex(DatabaseError, "append-only"):
            raw_sql("DELETE FROM ledger_morningclose")


class CorrectionTests(MorningCase):
    def setUp(self):
        super().setUp()
        self.decide("may")
        self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})

    def request(self, item="pre.ster", slot=2, proposed=None, reason="Typed 83 instead of 84 (test)", who=None, dev=None):
        return self.send("correction.request", {"item_key": item, "slot": slot, "proposed": proposed or {"number": "2", "value": "84"},
                                                "reason": reason}, who=who, dev=dev)[0]

    def decide_corr(self, who, rid, verb, note="Checked the paper copy (test)"):
        self.client.force_login(who.user)
        return self.client.post(f"/api/v1/manager/corrections/{rid}/{verb}", {"note": note}, content_type="application/json")

    def test_a_request_is_typed_once_with_a_reason_and_a_valid_value(self):
        r = self.request()
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(CorrectionRequest.objects.count(), 1)
        self.assertEqual(self.request(reason=" ")["reason_code"], "reasons_required")
        self.assertEqual(self.request(proposed={"number": "2", "value": "warm"})["reason_code"], "not_a_number")
        self.assertEqual(self.request(item="pre.nothing")["reason_code"], "unknown_item")

    def test_a_request_needs_a_closed_morning(self):
        rid2 = __import__("ledger.tests.helpers", fromlist=["x"]).record_id_for(self.ab_a, __import__("ledger.tests.helpers", fromlist=["x"]).now_sa().date(), "Shift 7")
        from .helpers import open_msg
        results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift 7")]))
        self.rid = rid2
        self.assertEqual(self.request()["reason_code"], "record_not_closed")

    def test_approval_by_the_regional_manager_changes_the_value_keeps_the_old_one_and_tells_the_inspector(self):
        req = self.request()["request_id"]
        self.client.force_login(self.rm.user)
        listed = self.client.get("/api/v1/manager/corrections").json()["corrections"]
        self.assertEqual([(c["request_id"], c["can_decide"]) for c in listed], [(req, True)])
        self.assertEqual(listed[0]["current"], {"number": "2", "value": "83"})
        r = self.decide_corr(self.rm, req, "approve")
        self.assertEqual(r.status_code, 200, r.content)
        vals = current_values(DailyRecord.objects.get(pk=self.rid))
        self.assertEqual(vals["pre.ster#2"], {"number": "2", "value": "84"})
        h = HistoryEntry.objects.get()
        self.assertEqual((h.route, h.changed_by_id), ("correction_approved", self.rm.pk))
        self.assertEqual(Entry.objects.get(pk=h.old_entry_id).value_text, "83")
        new = Entry.objects.get(pk=h.new_entry_id)
        self.assertEqual((new.value_text, str(new.via_correction_id)), ("84", req))
        n = Notification.objects.get(person=self.insp1)
        self.assertIn("approved", n.text)
        self.assertIn("Sterilizer reading 2", n.text)         # 28 Nov 2026: the answer in the inspector's words (ledger/words.py)
        self.client.force_login(self.insp1.user)
        self.assertEqual(len(self.client.get("/api/v1/me/notifications").json()["notifications"]), 1)
        st = self.state()
        self.assertTrue(st["closed"])
        self.assertTrue(st["out_of_date"])            # R12: the decision covered 83; the record now says 84

    def test_the_assistant_regional_manager_may_approve_too(self):
        req = self.request()["request_id"]
        self.assertEqual(self.decide_corr(self.arm, req, "approve").status_code, 200)

    def test_a_rejection_changes_nothing_and_tells_the_inspector(self):
        req = self.request()["request_id"]
        self.assertEqual(self.decide_corr(self.rm, req, "reject").status_code, 200)
        self.assertEqual(current_values(DailyRecord.objects.get(pk=self.rid))["pre.ster#2"], {"number": "2", "value": "83"})
        self.assertEqual(HistoryEntry.objects.count(), 0)
        self.assertIn("rejected", Notification.objects.get(person=self.insp1).text)

    def test_the_requester_and_an_inspector_cannot_approve_and_the_list_says_so(self):
        from people.models import Assignment
        Assignment.objects.create(person=self.insp1, role_id="rm", scope_type="province", scope_value="PN")   # holds two roles
        req = self.request()["request_id"]
        self.assertEqual(self.decide_corr(self.insp1, req, "approve").status_code, 403)
        self.client.force_login(self.insp1.user)
        self.assertEqual([c["can_decide"] for c in self.client.get("/api/v1/manager/corrections").json()["corrections"]], [False])
        self.assertEqual(self.decide_corr(self.insp2, req, "approve").status_code, 403)
        self.assertEqual(self.decide_corr(self.rm_s, req, "approve").status_code, 403)
        self.assertEqual(self.decide_corr(self.rm, req, "approve").status_code, 200)
        self.assertEqual(self.decide_corr(self.rm, req, "reject").status_code, 409)

    def test_the_database_refuses_an_approval_by_the_requester(self):
        req = self.request()["request_id"]
        with self.assertRaisesRegex(DatabaseError, "requester"):
            raw_sql("INSERT INTO ledger_correctionoutcome (request_id, record_id, outcome, note, decided_by_id, decided_at) VALUES (%s, %s, 'approved', 'x', %s, now())",
                    (req, self.rid, self.insp1.pk))
        with self.assertRaisesRegex(DatabaseError, "may not decide"):
            raw_sql("INSERT INTO ledger_correctionoutcome (request_id, record_id, outcome, note, decided_by_id, decided_at) VALUES (%s, %s, 'approved', 'x', %s, now())",
                    (req, self.rid, self.insp2.pk))
        self.assertEqual(CorrectionOutcome.objects.count(), 0)

    def test_the_history_shows_in_the_ledger_view(self):
        req = self.request()["request_id"]
        self.decide_corr(self.rm, req, "approve")
        self.client.force_login(self.rm.user)
        body = self.client.get(f"/api/v1/records/{self.rid}/ledger").json()
        self.assertEqual(body["history"][0]["route"], "correction_approved")
        self.assertEqual((body["history"][0]["old"], body["history"][0]["new"]), ("2 83", "2 84"))
        self.assertTrue(body["chain_check"]["ok"])
        types = [e["event_type"] for e in body["events"]]
        for t in ("morning_close", "correction_request", "correction_outcome"):
            self.assertIn(t, types)
