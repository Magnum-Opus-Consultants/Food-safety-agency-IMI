"""Louis, 14 Nov 2026 ("stop recorded must be resolved and action taken recorded"), with Fable r3 P2-3 and P2-4.

A stop ("may NOT commence") recorded AFTER the Morning was closed:
- can be RESOLVED with the action taken (written text, who, server time): one NEW appended row; nothing recorded is changed;
- the resolution does NOT reopen the Morning (answers, a second close stay refused) and does NOT permit a MAY on the closed record;
- it lifts the stop: the record shows stop -> resolved with its action taken, and the Production lock of that stop ends (the closed
  Morning's signed decision counts again); an alert goes to the regional manager (development: the test inbox only);
- P2-3: the closed Morning's SIGNED decision stays the Morning's outcome; a stop after the close is its own line, with its own resolution,
  flagged for the regional manager when it was recorded on a later day or by another inspector than the one who closed. Never refused;
- P2-4: a stop after the close does not use up the ONE more MAY after an approved correction, and puts no second signature due."""
import datetime

from django.db import DatabaseError

from alerts.models import Alert, AlertDelivery
from ledger.models import Decision, DecisionResolution, Entry, MorningClose

from .helpers import raw_sql
from .test_close_and_corrections import SIG
from .test_one_more_decision import OneMoreDecisionCase


def resolution_sql(tc, decision_id):
    raw_sql("INSERT INTO ledger_decisionresolution (decision_id, record_id, message_id, resolution_text, resolved_by_id, resolved_at_device, resolved_at)"
            " VALUES (%s, %s, %s, 'Done (test)', %s, now(), now())", (str(decision_id), tc.rid, tc.receipt().pk, tc.insp1.pk))


class StopAfterCloseResolvedTests(OneMoreDecisionCase):
    """Set-up (OneMoreDecisionCase): a complete Morning decided MAY by inspector 1 and closed by inspector 1."""

    def probe_production(self):
        return self.put("prod.count", 101, {"data": {"line": 1, "species": "Cattle", "head": 12}})    # the Production payload (spec 29 Nov 2026)

    def production_sql(self):
        raw_sql("INSERT INTO ledger_entry (entry_id, message_id, record_id, part, item_key, slot, value_text, author_id, entered_at, status)"
                " VALUES (gen_random_uuid(), %s, %s, 'production', 'prod.count', 1, '9', %s, now(), 'applied')", (self.receipt().pk, self.rid, self.insp1.pk))

    def stop(self, who=None, dev=None, reasons="Stunner failed during the shift (test)"):
        return self.send("decision.record", {"verdict": "not", "reasons": reasons}, who=who, dev=dev)[0]

    def test_the_stop_after_the_close_is_resolved_with_the_action_taken(self):
        self.assertEqual(self.stop()["outcome"], "accepted")
        st = self.state()
        self.assertEqual((st["instruction_active"], st["needs_resolution"]), (True, True))
        self.assertEqual(self.probe_production()["reason_code"], "instruction_active")       # locked while the stop is open
        self.assertEqual(self.resolve("  ")["reason_code"], "reasons_required")              # the action taken is required
        r = self.resolve("Stunner replaced and tested; vet told (test)")
        self.assertEqual(r["outcome"], "accepted", r)
        st = self.state()
        self.assertEqual((st["instruction_active"], st["needs_resolution"], st["closed"]), (False, False, True))
        stop = st["stops_after_close"][0]
        self.assertEqual(stop["resolution"]["text"], "Stunner replaced and tested; vet told (test)")
        self.assertEqual(stop["resolution"]["resolved_by"], "insp1 (invented)")
        self.assertFalse(st["stop_after_close_open"])
        # the stop is lifted (instruction_active false above: no longer refused by the lock); the Production build (spec 29 Nov 2026)
        # then refuses Production on a CLOSED day on its own: record_closed, no longer instruction_active
        self.assertEqual(self.probe_production()["reason_code"], "record_closed")

    def test_the_resolution_reopens_nothing_and_allows_no_may(self):
        self.stop()
        close = MorningClose.objects.values().get()
        entries = list(Entry.objects.order_by("entry_id").values())
        self.resolve("Fixed (test)")
        self.assertEqual(MorningClose.objects.values().get(), close)
        self.assertEqual(list(Entry.objects.order_by("entry_id").values()), entries)
        self.assertEqual(self.put("pre.floor", 1, {"answer": "no"})["reason_code"], "record_closed")
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]["reason_code"], "record_closed")
        self.assertEqual(self.decide("may")["reason_code"], "record_closed")                  # no approved correction: no MAY
        self.assertEqual(self.resolve("Again (test)")["reason_code"], "resolution_not_applicable")   # once
        self.client.force_login(self.rm.user)
        self.assertTrue(self.client.get(f"/api/v1/records/{self.rid}/ledger").json()["chain_check"]["ok"])

    def test_the_resolution_raises_an_alert_for_the_regional_manager(self):
        self.stop()
        n = Alert.objects.count()
        self.resolve("Fixed (test)")
        a = Alert.objects.filter(alert_type="stop_resolved").get()
        self.assertEqual(Alert.objects.count(), n + 1)
        self.assertIn("resolved after the close", a.summary)
        self.assertTrue(all(d.recipient_address.endswith(".invalid") for d in AlertDelivery.objects.filter(alert=a)))

    def test_the_morning_outcome_stays_the_signed_decision_and_the_stop_is_its_own_line(self):
        """Fable r3 P2-3: the signed outcome of the Morning does not turn into NOT on the manager's page."""
        self.stop(who=self.insp2, dev=self.dev2)
        st = self.state()
        self.assertEqual((st["morning_state"], st["morning_outcome"]["verdict"]), ("decided_may", "may"))
        self.assertTrue(st["stop_after_close_open"])
        self.assertIn("by another inspector than the one who closed the Morning", st["stops_after_close"][0]["flags"])
        self.client.force_login(self.rm.user)
        row = next(x for x in self.client.get("/api/v1/manager/today").json()["records"] if x["record_id"] == self.rid)
        self.assertEqual(row["morning_state"], "decided_may")
        self.assertTrue(row["stop_after_close_open"])
        self.assertEqual(row["stop_after_close_flags"], ["by another inspector than the one who closed the Morning"])

    def test_a_stop_on_a_later_day_is_flagged_never_refused(self):
        later = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))) + datetime.timedelta(days=1)
        d = Decision.objects.create(message=self.receipt(), record_id=self.rid, decision_seq=0, verdict="not", reasons="Late stop (test)",
                                    facts_hash=self.state()["facts_hash"], fails_count=0, missing_count=0, decided_by=self.insp1, decided_at=later)
        st = self.state()
        self.assertIn("recorded on a later day than the record", next(s for s in st["stops_after_close"] if s["decision_id"] == str(d.decision_id))["flags"])

    def test_a_stop_puts_no_second_signature_due_and_does_not_use_up_the_one_more_may(self):
        """Fable r3 P2-4."""
        self.stop(who=self.insp2, dev=self.dev2)
        st = self.state()
        self.assertEqual((st["redecision_used"], st["resign_due"]), (False, False))
        self.assertEqual(self.resign()["reason_code"], "resign_not_due")                     # nobody signs another inspector's stop
        self.resolve("Fixed (test)")
        self.correct()                                                                       # an approved correction AFTER the stop
        st = self.state()
        self.assertTrue(st["redecision_allowed"], st)
        self.assertEqual(self.decide("may")["outcome"], "accepted")                          # the ONE more MAY is still there
        self.assertTrue(self.state()["resign_due"])
        self.assertEqual(self.resign()["outcome"], "accepted")
        self.assertEqual(self.stop(reasons="Another stop after the second signature (test)")["outcome"], "accepted")   # never refused
        st = self.state()
        self.assertEqual((st["resign_due"], st["resigned_at"] is not None, st["morning_state"]), (False, True, "decided_may"))

    def test_two_stops_after_the_close_resolving_the_latest_lifts_the_lock_no_dead_end(self):
        """Self-check of this build: only the LATEST decision can be resolved (R11), so with two stops after the close the earlier one
        could never be resolved and would lock for ever. Resolving the latest stop after the close resolves the situation."""
        self.stop(reasons="first stop (test)")
        self.stop(reasons="second stop (test)")
        self.assertEqual(self.resolve("Both causes fixed (test)")["outcome"], "accepted")
        st = self.state()
        self.assertEqual((st["instruction_active"], st["stop_after_close_open"], st["morning_state"]), (False, False, "decided_may"))
        # no dead end: the lock is lifted; Production on the closed day is refused as closed (spec 29 Nov 2026), not as locked
        self.assertEqual(self.probe_production()["reason_code"], "record_closed")
        with self.assertRaisesRegex(DatabaseError, "the day is closed"):                 # the database agrees
            self.production_sql()

    def test_the_database_lets_a_post_close_stop_be_resolved_but_not_a_decision_from_before_the_close(self):
        stop = Decision.objects.get(pk=self.stop()["decision_id"])
        resolution_sql(self, stop.decision_id)
        self.assertEqual(DecisionResolution.objects.count(), 1)

    def test_the_database_lifts_the_production_lock_only_for_a_resolved_post_close_stop(self):
        stop = self.stop()
        with self.assertRaisesRegex(DatabaseError, "may NOT commence"):
            self.production_sql()
        resolution_sql(self, stop["decision_id"])
        with self.assertRaisesRegex(DatabaseError, "the day is closed"):                 # lock lifted; the closed day refuses (spec 29 Nov 2026)
            self.production_sql()


class ClosedUnderAStopTests(OneMoreDecisionCase):
    """A Morning closed under its own NOT (a day with no slaughter): that NOT is the signed outcome, not a stop after the close."""

    def setUp(self):
        super(OneMoreDecisionCase, self).setUp()                  # MorningCase only: a complete Morning, no decision yet
        self.decide("not", "No slaughter today (test)")
        assert self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]["outcome"] == "accepted"

    def test_the_signed_stop_from_before_the_close_cannot_be_resolved_on_the_closed_morning(self):
        self.assertEqual(self.resolve("Fixed (test)")["reason_code"], "record_closed")
        with self.assertRaisesRegex(DatabaseError, "closed"):
            resolution_sql(self, Decision.objects.get().decision_id)
        st = self.state()
        self.assertEqual((st["morning_state"], st["instruction_active"], st["stops_after_close"]), ("decided_not", True, []))
