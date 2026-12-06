"""Codex round 2, finding D (14 Nov 2026). Louis's rule (Instructions log, 13 Nov 2026, point 10 of doc 41): "a stop is never refused,
information always flows in". A valid "may NOT commence" (a stop, with written reasons) was still refused:
- as decision_incomplete when the Morning was not fully answered (decide_check required completeness for BOTH verdicts), and
- as record_closed after the Morning was closed under MAY, by the program AND by the database's closed-decision guard (0012).
Now a NOT is accepted on an incomplete Morning (completeness is required for MAY only) and on a closed Morning (as a new decision row
after the close; nothing already recorded changes and the Morning stays closed). Written before the change; the stop tests failed."""
from django.db import DatabaseError, IntegrityError

from alerts.models import Alert
from ledger.models import Decision, Entry, LedgerEvent, MorningClose

from .helpers import entry_msg, raw_sql, results, sync
from .test_close_and_corrections import SIG
from .test_decisions import MorningCase


def insert_decision_sql(tc, verdict, missing=0, reasons="r (test)"):
    raw_sql("INSERT INTO ledger_decision (decision_id, message_id, record_id, decision_seq, verdict, reasons, facts_hash, fails_count,"
            " missing_count, decided_by_id, decided_at, received_at) VALUES (gen_random_uuid(), %s, %s, 0, %s, %s, 'x', 0, %s, %s, now(), now())",
            (tc.receipt().pk, tc.rid, verdict, reasons, missing, tc.insp1.pk))


class StopOnAnIncompleteMorningTests(MorningCase):
    def setUp(self):
        super().setUp()
        self.put("pre.ster", 2, {"clear": True})                 # a sterilizer reading is missing: the Morning is not complete
        assert self.state()["missing"], "the Morning must be incomplete for these tests"

    def probe(self):
        return results(sync(self, self.insp1, self.dev1, [entry_msg(self, self.rid, "prod.count", 1, {"value": "12"})]))[0]

    def test_a_stop_with_reasons_is_recorded_although_answers_are_missing(self):
        r = self.decide("not", "Sterilizer 1 failed, the rest not checked yet (test)")
        self.assertEqual(r["outcome"], "accepted", r)
        d = Decision.objects.get()
        self.assertEqual(d.verdict, "not")
        self.assertGreater(d.missing_count, 0, "what was still missing is recorded with the stop, not hidden")
        st = self.state()
        self.assertEqual((st["morning_state"], st["instruction_active"]), ("decided_not", True))

    def test_the_stop_raises_its_alert_and_locks_production(self):
        self.decide("not", "Sterilizer failed (test)")
        self.assertEqual(Alert.objects.filter(alert_type="may_not_commence").count(), 1)
        self.assertEqual(self.probe()["reason_code"], "instruction_active")

    def test_a_stop_still_needs_written_reasons(self):
        self.assertEqual(self.decide("not", "")["reason_code"], "reasons_required")
        self.assertEqual(Decision.objects.count(), 0)

    def test_a_may_still_needs_a_complete_morning(self):
        self.assertEqual(self.decide("may")["reason_code"], "decision_incomplete")

    def test_the_database_takes_a_stop_with_missing_answers_but_still_refuses_a_may(self):
        with self.assertRaises(IntegrityError):
            insert_decision_sql(self, "may", missing=1)          # first: after a NOT, R10 (no resolution) would refuse a MAY anyway
        insert_decision_sql(self, "not", missing=3)
        self.assertEqual(Decision.objects.get().missing_count, 3)

    def test_an_incomplete_morning_cannot_be_closed_by_the_program_or_the_database(self):
        """The close signs a complete Morning (before, every decision needed one, so this held by itself)."""
        self.decide("not", "Sterilizer failed (test)")
        r = self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]
        self.assertEqual(r["reason_code"], "decision_incomplete")
        self.assertFalse(MorningClose.objects.exists())
        with self.assertRaisesRegex(DatabaseError, "incomplete"):
            raw_sql("INSERT INTO ledger_morningclose (record_id, message_id, closed_by_id, signature_png, content_hash, closed_at)"
                    " VALUES (%s, %s, %s, '\\x89504e47'::bytea, 'x', now())", (self.rid, self.receipt().pk, self.insp1.pk))


class StopOnAClosedMorningTests(MorningCase):
    def setUp(self):
        super().setUp()
        self.decide("may")
        r = self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]
        assert r["outcome"] == "accepted", r

    def test_a_stop_after_the_close_is_recorded_without_a_correction(self):
        r = self.decide("not", "Stunner failed during the shift (test)")
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(list(Decision.objects.order_by("decision_seq").values_list("verdict", flat=True)), ["may", "not"])
        st = self.state()
        # CHANGED ON PURPOSE (14 Nov 2026, form-v2 build, last item): Louis 'stop recorded must be resolved and action taken recorded'; Fable r3 P2-3/P2-4: a stop after the close is its own line, resolvable, does not use up the one more MAY and puts no signature due.
        # Was: morning_state decided_not, redecision_used and resign_due true, the resolution refused record_closed.
        self.assertEqual((st["closed"], st["instruction_active"], st["morning_state"], st["stop_after_close_open"]), (True, True, "decided_may", True))
        self.assertEqual(Alert.objects.filter(alert_type="may_not_commence").count(), 1)
        self.assertEqual((st["redecision_used"], st["resign_due"]), (False, False))
        self.assertEqual(self.resolve("Fixed (test)")["outcome"], "accepted")               # a stop after the close is resolved

    def test_the_stop_changes_nothing_already_recorded_and_the_morning_stays_closed(self):
        close = MorningClose.objects.values().get()
        entries = list(Entry.objects.order_by("entry_id").values())
        first = Decision.objects.values().get()
        self.decide("not", "Stunner failed during the shift (test)")
        self.assertEqual(MorningClose.objects.values().get(), close, "the close row is exactly as it was")
        self.assertEqual(list(Entry.objects.order_by("entry_id").values()), entries, "no answer changed")
        self.assertEqual(Decision.objects.filter(decision_seq=1).values().get(), first, "the earlier decision is exactly as it was")
        self.assertEqual(self.put("pre.floor", 1, {"answer": "no"})["reason_code"], "record_closed")      # answers stay closed
        self.client.force_login(self.rm.user)
        chain = self.client.get(f"/api/v1/records/{self.rid}/ledger").json()["chain_check"]
        self.assertTrue(chain["ok"], chain)
        types = list(LedgerEvent.objects.filter(record_id=self.rid).order_by("chain_seq").values_list("event_type", flat=True))
        self.assertEqual(types[-2:], ["morning_close", "decision"], "the stop is chained AFTER the close")

    def test_a_may_on_a_closed_morning_still_needs_an_approved_correction(self):
        self.assertEqual(self.decide("may")["reason_code"], "record_closed")

    def test_the_database_takes_a_stop_on_a_closed_morning_and_still_refuses_a_may(self):
        insert_decision_sql(self, "not")
        self.assertEqual(Decision.objects.count(), 2)
        with self.assertRaisesRegex(DatabaseError, "closed"):
            insert_decision_sql(self, "may")

    def test_a_second_stop_is_recorded_too(self):
        self.assertEqual(self.decide("not", "first (test)")["outcome"], "accepted")
        self.assertEqual(self.decide("not", "second (test)")["outcome"], "accepted")
        self.assertEqual(Decision.objects.count(), 3)

    def test_the_stop_still_needs_written_reasons(self):
        self.assertEqual(self.decide("not", " ")["reason_code"], "reasons_required")
