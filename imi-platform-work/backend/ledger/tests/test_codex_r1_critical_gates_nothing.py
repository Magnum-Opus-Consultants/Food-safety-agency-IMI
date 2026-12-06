"""Louis, 13 Nov 2026 (after the D1 and D9 builds): "If there's a critical finding, there is something very bad going on. But the facility
needs the opportunity to fix it. So there's no absolute hold on any of the production when there is a critical. The line can be stopped
by the inspector and the veterinarian, but it is up to them. Our system will have to go on recording irrespective of the finding. The
call cannot be worked into a system like this."

A Critical non-conformance is recorded, alerts and shows to the manager. It gates NOTHING: no refusal of a MAY decision, of the
resolution, of the Morning close or of the second signature because a Critical is open. Kept apart (and still held): the inspector's
OWN "may NOT commence" (it locks Production, R13; a MAY after it needs its resolution, R10). The earlier D1 close rule (close refused
while the latest decision is NOT and a hold is open) worked only through the Critical hold, so it goes with it: see BUILD-LOG.md.
Written before the change; the tests marked (failed) failed on the old code."""
from django.db import DatabaseError

from ledger.models import MorningClose, MorningResign

from .helpers import raw_sql
from .test_close_and_corrections import SIG
from .test_decisions import MorningCase
from .test_one_more_decision import OneMoreDecisionCase


class CloseWithAStopAndACriticalTests(MorningCase):
    def close(self):
        return self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]

    def test_the_close_is_not_refused_for_an_open_critical_under_a_stop(self):          # (failed)
        self.decide("not", "Sterilizer below 82 (test)")
        self.nc("Critical")
        r = self.close()
        self.assertEqual(r["outcome"], "accepted", r)
        st = self.state()
        self.assertEqual((st["closed"], st["morning_state"], len(st["open_holds"])), (True, "decided_not", 1))

    def test_the_close_is_not_refused_for_an_open_critical_after_a_may(self):
        self.decide("may")
        self.nc("Critical")
        self.assertEqual(self.close()["outcome"], "accepted")

    def test_the_state_no_longer_carries_a_close_gate(self):                            # (failed)
        self.decide("not", "Sterilizer below 82 (test)")
        self.nc("Critical")
        self.assertNotIn("close_needs_release", self.state())

    def test_the_database_accepts_the_close_on_its_own_too(self):                       # (failed)
        self.decide("not", "Sterilizer below 82 (test)")
        self.nc("Critical")
        raw_sql("INSERT INTO ledger_morningclose (record_id, message_id, closed_by_id, signature_png, content_hash, closed_at)"
                " VALUES (%s, %s, %s, 'x'::bytea, 'x', now())", (self.rid, self.receipt().pk, self.insp1.pk))
        self.assertEqual(MorningClose.objects.count(), 1)

    def test_a_critical_changes_no_decision_and_locks_no_production(self):
        self.decide("may")
        self.nc("Critical")
        st = self.state()
        self.assertEqual((st["morning_state"], st["instruction_active"]), ("decided_may", False))

    def test_the_inspectors_own_stop_still_needs_its_resolution_before_a_may(self):      # kept (R10)
        self.decide("not", "Sterilizer below 82 (test)")
        self.assertEqual(self.decide("may")["reason_code"], "needs_resolution")


class OneMoreDecisionWithACriticalTests(OneMoreDecisionCase):
    """The one more decision can end in "NOT". With a Critical open that used to make the second signature wait for a release; now it
    never waits for a Critical, so this path ends by itself."""

    def test_a_stop_after_the_correction_is_its_own_line_resolvable_with_a_critical_open(self):
        """CHANGED ON PURPOSE (14 Nov 2026, form-v2 build, last item): Louis 'stop recorded must be resolved and action taken recorded'; Fable r3 P2-3/P2-4: a stop after the close is its own line, resolvable, does not use up the one more MAY and puts no signature due.
        Was: a NOT as the one more decision, signed again at once. Now: a NOT after the close is a stop after the close (no signature due);
        it is resolved with the action taken, an open Critical gates nothing, and the ONE more MAY is still there."""
        self.nc("Critical")
        self.correct(value="80")
        self.assertEqual(self.decide("not", "Sterilizer 2 below 82 (test)")["outcome"], "accepted")
        st = self.state()
        self.assertEqual((st["resign_due"], st["redecision_used"], st["stop_after_close_open"], len(st["open_holds"])), (False, False, True, 1))
        self.assertEqual(self.resign()["reason_code"], "resign_not_due")
        self.assertEqual(self.resolve("Sterilizer 2 repaired (test)")["outcome"], "accepted")
        self.assertEqual(self.decide("may", "Sterilizer 2 re-tested (test)")["outcome"], "accepted")
        self.assertEqual(self.resign()["outcome"], "accepted")
        self.assertEqual(MorningResign.objects.count(), 1)

    def test_a_may_as_the_one_more_decision_is_not_refused_for_an_open_critical(self):                      # (failed)
        self.nc("Critical")
        self.correct(value="80")
        self.assertEqual(self.decide("may", "Sterilizer 2 re-tested (test)")["outcome"], "accepted")
