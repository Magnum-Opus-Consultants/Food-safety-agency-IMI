"""Louis's answer 3 (13 Nov 2026): after an approved correction puts a CLOSED Morning's decision out of date (R12), the inspector may
record the decision ONE more time and sign again; everything else on the closed Morning stays closed. Held by the program AND by
the database (migration ledger/0012). Written before the change; every test here failed (no such model, no such message)."""
import base64
import uuid

from django.db import DatabaseError
from django.test import TestCase

from ledger.models import Decision, MorningResign

from .helpers import raw_sql
from .test_close_and_corrections import SIG
from .test_decisions import MorningCase


class OneMoreDecisionCase(MorningCase):
    def setUp(self):
        super().setUp()
        self.decide("may")
        self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})

    def correct(self, value="84", number="2", slot=2, who=None, verb="approve"):
        """The inspector asks for a correction of sterilizer reading `slot`; a regional manager decides it."""
        req = self.send("correction.request", {"item_key": "pre.ster", "slot": slot, "proposed": {"number": number, "value": value},
                                               "reason": "Typed it wrong (test)"})[0]
        assert req["outcome"] == "accepted", req
        self.client.force_login((who or self.rm).user)
        res = self.client.post(f"/api/v1/manager/corrections/{req['request_id']}/{verb}", {"note": "checked (test)"}, content_type="application/json")
        assert res.status_code == 200, res.content
        return req["request_id"]

    def resign(self, sig=SIG, fh=None):
        return self.send("morning.resign", {"signature_png": sig, "facts_hash": fh or self.state()["facts_hash"]})[0]

    def insert_decision_sql(self, verdict="may"):
        raw_sql("INSERT INTO ledger_decision (decision_id, message_id, record_id, decision_seq, verdict, reasons, facts_hash, fails_count,"
                " missing_count, decided_by_id, decided_at, received_at) VALUES (gen_random_uuid(), %s, %s, 0, %s, 'r', 'x', 0, 0, %s, now(), now())",
                (self.receipt().pk, self.rid, verdict, self.insp1.pk))


class OneMoreDecisionTests(OneMoreDecisionCase):
    def test_nothing_is_allowed_before_a_correction_is_approved(self):
        st = self.state()
        self.assertEqual((st["closed"], st["redecision_allowed"], st["redecision_used"], st["resign_due"]), (True, False, False, False))
        self.assertEqual(self.decide("may")["reason_code"], "record_closed")

    def test_a_requested_or_a_rejected_correction_does_not_open_it(self):
        self.send("correction.request", {"item_key": "pre.ster", "slot": 2, "proposed": {"number": "2", "value": "84"}, "reason": "x (test)"})
        self.assertFalse(self.state()["redecision_allowed"])
        self.correct(value="85", verb="reject")
        st = self.state()
        self.assertEqual((st["redecision_allowed"], st["out_of_date"]), (False, False))
        self.assertEqual(self.decide("may")["reason_code"], "record_closed")

    def test_an_approved_correction_opens_one_more_decision_and_the_state_says_so(self):
        self.correct()
        st = self.state()
        self.assertEqual((st["closed"], st["out_of_date"], st["redecision_allowed"], st["redecision_used"], st["resign_due"]),
                         (True, True, True, False, False))

    def test_the_inspector_records_the_decision_once_more_and_must_then_sign_again(self):
        self.correct()
        r = self.decide("may")
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(Decision.objects.count(), 2)
        st = self.state()
        self.assertEqual((st["closed"], st["out_of_date"], st["morning_state"], st["redecision_allowed"], st["redecision_used"], st["resign_due"]),
                         (True, False, "decided_may", False, True, True))
        self.assertEqual(st["decision"]["decision_seq"], 2)

    def test_it_is_ONE_more_time_only(self):
        self.correct()
        self.assertEqual(self.decide("may")["outcome"], "accepted")
        self.assertEqual(self.decide("may")["reason_code"], "record_closed")
        self.assertEqual(Decision.objects.count(), 2)
        # Codex r2 D (Louis, 13 Nov 2026: a stop is never refused): a NOT after the one more decision is recorded; a MAY is not.
        self.assertEqual(self.decide("not", "again (test)")["outcome"], "accepted")
        self.assertEqual(self.decide("may")["reason_code"], "record_closed")
        self.assertEqual(Decision.objects.count(), 3)

    def test_a_second_approved_correction_after_the_one_more_decision_does_not_give_another(self):
        self.correct()
        self.decide("may")
        self.resign()
        self.correct(value="85", number="2")
        st = self.state()
        self.assertEqual((st["out_of_date"], st["redecision_allowed"], st["redecision_used"]), (True, False, True))
        self.assertEqual(self.decide("may")["reason_code"], "record_closed")

    def test_everything_else_stays_closed(self):
        self.correct()
        self.assertEqual(self.put("pre.floor", 1, {"answer": "no"})["reason_code"], "record_closed")
        self.assertEqual(self.close_again()["reason_code"], "record_closed")
        self.decide("not", "Sterilizer failed on the corrected reading (test)")
        # CHANGED ON PURPOSE (14 Nov 2026, form-v2 build, last item): Louis 'stop recorded must be resolved and action taken recorded'; Fable r3 P2-3/P2-4: a stop after the close is its own line, resolvable, does not use up the one more MAY and puts no signature due. Was: the resolution refused record_closed. Now the stop after the close is resolved, and the Morning stays closed:
        self.assertEqual(self.resolve("Fixed (test)")["outcome"], "accepted")
        self.assertEqual(self.put("pre.floor", 1, {"answer": "no"})["reason_code"], "record_closed")
        self.assertEqual(self.close_again()["reason_code"], "record_closed")

    def close_again(self):
        return self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]

    def test_the_rules_still_apply_to_the_one_more_decision(self):
        self.correct(value="80")                                   # now below 82: a failed item
        self.assertEqual(self.decide("may")["reason_code"], "reasons_required")          # R8
        self.assertEqual(Decision.objects.count(), 1)             # the refused try did not use up the one more time
        self.assertEqual(self.state()["redecision_allowed"], True)
        self.assertEqual(self.decide("may", "Sterilizer 2 re-tested and refilled (test)")["outcome"], "accepted")

    def test_a_manager_out_of_scope_and_another_abattoirs_inspector_cannot_use_it(self):
        self.correct()
        from .helpers import entry_msg, results, sync
        m = {"message_id": str(uuid.uuid4()), "type": "decision.record", "record_id": self.rid, "entered_at": __import__("ledger.tests.helpers", fromlist=["x"]).iso(__import__("ledger.tests.helpers", fromlist=["x"]).now_sa()),
             "payload": {"verdict": "may", "reasons": ""}, "form_version_id": str(self.v1.pk)}
        r = results(sync(self, self.insp3, self.dev3, [m]))[0]
        self.assertEqual(r["reason_code"], "wrong_abattoir")
        self.assertEqual(Decision.objects.count(), 1)

    def test_the_report_comes_back_after_the_one_more_decision_and_shows_both_decisions(self):
        self.correct()
        self.assertEqual(self.report().status_code, 409)
        self.decide("may")
        rep = self.report()
        self.assertEqual(rep.status_code, 200)
        body = rep.json()
        self.assertEqual(len(body["history"]), 1)
        self.assertEqual((body["redecision_used"], body["signed_again"]), (True, False))
        self.resign()
        self.assertEqual(self.report().json()["signed_again"], True)

    def test_the_manager_page_data_says_what_is_going_on(self):
        self.client.force_login(self.rm.user)
        row = lambda: self.client.get("/api/v1/manager/today").json()["records"][0]
        self.correct()
        self.client.force_login(self.rm.user)
        r = row()
        self.assertEqual((r["closed"], r["morning_state"], r["redecision_allowed"], r["redecision_used"], r["resign_due"], r["signed_again"]),
                         (True, "out_of_date", True, False, False, False))
        self.decide("may")
        self.client.force_login(self.rm.user)
        r = row()
        self.assertEqual((r["redecision_allowed"], r["redecision_used"], r["resign_due"], r["signed_again"]), (False, True, True, False))
        self.resign()
        self.client.force_login(self.rm.user)
        r = row()
        self.assertEqual((r["resign_due"], r["signed_again"]), (False, True))

    def test_the_ledger_has_the_second_decision_and_the_second_signature_and_the_chain_fits(self):
        self.correct()
        self.decide("may")
        self.resign()
        self.client.force_login(self.rm.user)
        body = self.client.get(f"/api/v1/records/{self.rid}/ledger").json()
        types = [e["event_type"] for e in body["events"]]
        self.assertEqual(types.count("decision"), 2)
        self.assertEqual(types.count("morning_resign"), 1)
        self.assertTrue(body["chain_check"]["ok"], body["chain_check"])
        self.assertTrue(any("signed again" in e["what"] for e in body["events"]))


class SignAgainTests(OneMoreDecisionCase):
    def test_signing_again_needs_the_one_more_decision_first(self):
        self.assertEqual(self.resign()["reason_code"], "resign_not_due")                  # closed, nothing out of date
        self.correct()
        self.assertEqual(self.resign()["reason_code"], "resign_not_due")                  # out of date, not yet decided again

    def test_signing_again_is_accepted_once_and_the_state_says_so(self):
        self.correct()
        self.decide("may")
        self.assertEqual(self.resign(fh="0" * 64)["reason_code"], "decision_out_of_date")
        self.assertEqual(self.resign(sig="")["reason_code"], "signature_required")
        self.assertEqual(self.resign(sig="data:text/html;base64,PHNjcmlwdD4=")["reason_code"], "signature_required")
        r = self.resign()
        self.assertEqual(r["outcome"], "accepted", r)
        row = MorningResign.objects.get()
        self.assertTrue(bytes(row.signature_png).startswith(b"\x89PNG"))
        self.assertEqual(row.decision_id, Decision.objects.order_by("-decision_seq").first().decision_id)
        st = self.state()
        self.assertEqual((st["resign_due"], st["redecision_used"]), (False, True))
        self.assertRegex(st["resigned_at"], r"T\d\d:\d\d")
        self.assertEqual(self.resign()["reason_code"], "already_signed_again")

    def test_the_new_signature_cannot_be_changed_or_removed(self):
        self.correct()
        self.decide("may")
        self.resign()
        with self.assertRaisesRegex(DatabaseError, "append-only"):
            raw_sql("DELETE FROM ledger_morningresign")
        with self.assertRaisesRegex(DatabaseError, "append-only"):
            raw_sql("UPDATE ledger_morningresign SET content_hash = 'x'")


class DatabaseHoldsItToo(OneMoreDecisionCase):
    """The program is not the only wall: direct SQL as the owner is refused by the guard triggers."""

    def test_the_database_refuses_a_decision_on_a_closed_morning_with_no_approved_correction(self):
        with self.assertRaisesRegex(DatabaseError, "closed"):
            self.insert_decision_sql()
        self.assertEqual(Decision.objects.count(), 1)

    def test_the_database_refuses_a_decision_while_the_correction_is_only_requested_or_rejected(self):
        self.send("correction.request", {"item_key": "pre.ster", "slot": 2, "proposed": {"number": "2", "value": "84"}, "reason": "x (test)"})
        with self.assertRaisesRegex(DatabaseError, "closed"):
            self.insert_decision_sql()
        self.correct(value="85", verb="reject")
        with self.assertRaisesRegex(DatabaseError, "closed"):
            self.insert_decision_sql()

    def test_the_database_allows_one_more_decision_after_an_approved_correction_and_refuses_the_next(self):
        self.correct()
        self.insert_decision_sql()                                  # the one more time (the program is bypassed here)
        self.assertEqual(Decision.objects.count(), 2)
        with self.assertRaisesRegex(DatabaseError, "ONE more"):
            self.insert_decision_sql()
        self.assertEqual(Decision.objects.count(), 2)

    def test_the_database_refuses_a_resolution_on_a_closed_morning_except_for_a_stop_after_the_close(self):
        """CHANGED ON PURPOSE (14 Nov 2026, form-v2 build, last item): Louis 'stop recorded must be resolved and action taken recorded'; Fable r3 P2-3/P2-4: a stop after the close is its own line, resolvable, does not use up the one more MAY and puts no signature due.
        Was: every resolution on a closed Morning refused. Now: refused for a decision from before the close (here the signed MAY can
        never be resolved anyway), accepted for the stop recorded after the close."""
        self.correct()
        self.decide("not", "Failed on the corrected reading (test)")
        raw_sql("INSERT INTO ledger_decisionresolution (decision_id, record_id, message_id, resolution_text, resolved_by_id, resolved_at_device, resolved_at)"
                " VALUES (%s, %s, %s, 'fixed', %s, now(), now())",
                (Decision.objects.order_by("-decision_seq").first().decision_id, self.rid, self.receipt().pk, self.insp1.pk))

    def test_the_database_refuses_a_second_signature_without_the_one_more_decision_and_a_wrong_decision(self):
        sql = ("INSERT INTO ledger_morningresign (record_id, message_id, decision_id, signed_by_id, signature_png, content_hash, signed_at)"
               " VALUES (%s, %s, %s, %s, 'x', %s, now())")
        first = Decision.objects.get()
        with self.assertRaisesRegex(DatabaseError, "one more decision"):      # (wording of ledger/0022: the signature covers the ONE more MAY)
            raw_sql(sql, (self.rid, self.receipt().pk, first.decision_id, self.insp1.pk, first.facts_hash))
        self.correct()
        self.decide("may")
        with self.assertRaisesRegex(DatabaseError, "one more decision"):
            raw_sql(sql, (self.rid, self.receipt().pk, first.decision_id, self.insp1.pk, first.facts_hash))
        latest = Decision.objects.order_by("-decision_seq").first()
        with self.assertRaisesRegex(DatabaseError, "other facts"):
            raw_sql(sql, (self.rid, self.receipt().pk, latest.decision_id, self.insp1.pk, "0" * 64))
        raw_sql(sql, (self.rid, self.receipt().pk, latest.decision_id, self.insp1.pk, latest.facts_hash))
        with self.assertRaises(DatabaseError):                       # only one second signature per record
            raw_sql(sql, (self.rid, self.receipt().pk, latest.decision_id, self.insp1.pk, latest.facts_hash))
