"""Review decision D2 (13 Nov 2026), decided on technical grounds, written before the change. (Changed by Louis the same day: only a
MAY is refused on an old picture; a stop is recorded. Its first form, refusing both, is what the docstring below describes.)

Before: a decision whose phone fingerprint (phone_facts_hash) differed from the server's was accepted with the warning
`phone_view_differs`, so an inspector could record "MAY commence" on facts never seen (for example another inspector's
failed item). Now it is refused with `decision_out_of_date`, exactly as the Morning close already does when its fingerprint
differs. A decision that carries no fingerprint is still accepted (the phone always sends one; other callers may not)."""
from ledger.models import Decision

from .helpers import entry_msg, results, sync
from .test_decisions import MorningCase


class DecisionFingerprintTests(MorningCase):
    def other_inspector_changes_an_answer(self):
        """insp2's phone has seen the day (ledger number n) and changes an answer: the server's facts are no longer insp1's facts."""
        seen = self.state()["last_chain_seq"]
        r = results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "no"}, base=seen)]))[0]
        self.assertEqual(r["outcome"], "accepted", r)

    def decide_with(self, verdict, fh, reasons=""):
        p = {"verdict": verdict, "reasons": reasons}
        if fh is not None:
            p["phone_facts_hash"] = fh
        return self.send("decision.record", p)[0]

    def test_a_may_on_facts_the_phone_never_saw_is_refused(self):
        stale = self.state()["facts_hash"]
        self.other_inspector_changes_an_answer()
        r = self.decide_with("may", stale)
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "decision_out_of_date"), r)
        self.assertEqual(Decision.objects.count(), 0)                 # nothing was recorded
        self.assertEqual(self.state()["morning_state"], "in_progress")

    def test_a_not_on_facts_the_phone_never_saw_is_RECORDED(self):
        # Louis, 13 Nov 2026 (D2, changed): only a MAY is refused on an old picture; a stop is never refused for that reason
        # (see test_codex_r1_d2_stop_never_refused).
        stale = self.state()["facts_hash"]
        self.other_inspector_changes_an_answer()
        r = self.decide_with("not", stale, "Sterilizer below 82 (test)")
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(Decision.objects.count(), 1)

    def test_after_seeing_the_new_facts_the_same_inspector_can_decide(self):
        stale = self.state()["facts_hash"]
        self.other_inspector_changes_an_answer()
        self.assertEqual(self.decide_with("may", stale)["outcome"], "rejected")
        fresh = self.state()["facts_hash"]
        self.assertNotEqual(fresh, stale)
        r = self.decide_with("may", fresh, "Floor cleaned again before the start (test)")      # the failed item now needs a reason
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertNotIn("phone_view_differs", r.get("warnings") or [])
        self.assertEqual(Decision.objects.count(), 1)

    def test_a_decision_with_the_servers_own_fingerprint_is_accepted_without_a_warning(self):
        r = self.decide_with("may", self.state()["facts_hash"])
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertNotIn("phone_view_differs", r.get("warnings") or [])

    def test_a_not_with_no_fingerprint_is_still_accepted(self):
        # (Codex round 1 appendix, 13 Nov 2026: a MAY with none is refused now; see test_codex_r1_appendix_decision_fingerprint.)
        self.assertEqual(self.decide_with("not", None, "Sterilizer below 82 (test)")["outcome"], "accepted")

    def test_the_refusal_is_the_same_one_the_close_gives(self):
        self.decide("may")
        st = self.state()
        self.other_inspector_changes_an_answer()
        import base64
        sig = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()
        c = self.send("morning.close", {"signature_png": sig, "facts_hash": st["facts_hash"]})[0]
        self.assertEqual(c["reason_code"], "decision_out_of_date")     # the close: the same code as the decision now gives
