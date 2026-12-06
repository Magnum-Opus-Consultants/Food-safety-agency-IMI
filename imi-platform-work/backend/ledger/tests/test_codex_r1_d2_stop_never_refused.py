"""Louis, 13 Nov 2026 (D2, changed): a decision made on an out-of-date picture is refused ONLY when it is MAY. A "may NOT
commence" (a stop) is NEVER refused for that reason: information must always flow into the system. Written before the change;
the NOT tests failed (the stop was refused with decision_out_of_date)."""
from ledger.models import Decision

from .helpers import entry_msg, results, sync
from .test_decisions import MorningCase


class StopIsNeverRefusedForAnOldPictureTests(MorningCase):
    def other_inspector_changes_an_answer(self):
        seen = self.state()["last_chain_seq"]
        r = results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "no"}, base=seen)]))[0]
        self.assertEqual(r["outcome"], "accepted", r)

    def decide_with(self, verdict, fh, reasons=""):
        p = {"verdict": verdict, "reasons": reasons}
        if fh is not None:
            p["phone_facts_hash"] = fh
        return self.send("decision.record", p)[0]

    def test_a_stop_on_an_old_picture_is_recorded(self):
        old = self.state()["facts_hash"]
        self.other_inspector_changes_an_answer()
        r = self.decide_with("not", old, "Sterilizer below 82 (test)")
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(Decision.objects.get().verdict, "not")
        self.assertEqual(self.state()["morning_state"], "decided_not")

    def test_the_stop_is_stored_against_the_servers_facts_not_the_phones_old_ones(self):
        old = self.state()["facts_hash"]
        self.other_inspector_changes_an_answer()
        fresh = self.state()["facts_hash"]
        self.assertNotEqual(old, fresh)
        self.decide_with("not", old, "Sterilizer below 82 (test)")
        self.assertEqual(Decision.objects.get().facts_hash, fresh)
        self.assertFalse(self.state()["out_of_date"])

    def test_the_phone_is_told_its_picture_differed_so_it_can_look_again(self):
        old = self.state()["facts_hash"]
        self.other_inspector_changes_an_answer()
        r = self.decide_with("not", old, "Sterilizer below 82 (test)")
        self.assertIn("phone_view_differs", r["warnings"])
        self.assertEqual(self.decide_with("not", self.state()["facts_hash"], "again (test)")["warnings"], [])

    def test_the_stop_raises_its_alert_as_always(self):
        from alerts.models import Alert
        old = self.state()["facts_hash"]
        self.other_inspector_changes_an_answer()
        self.decide_with("not", old, "Sterilizer below 82 (test)")
        self.assertEqual(Alert.objects.filter(alert_type="may_not_commence").count(), 1)

    def test_a_may_on_an_old_picture_is_still_refused(self):
        old = self.state()["facts_hash"]
        self.other_inspector_changes_an_answer()
        r = self.decide_with("may", old, "Floor cleaned again (test)")
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "decision_out_of_date"), r)
        self.assertEqual(Decision.objects.count(), 0)

    def test_a_stop_is_not_refused_on_an_old_picture_after_a_may_either(self):
        self.decide("may")
        old = self.state()["facts_hash"]
        results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "pre.soap", 1, {"answer": "no"}, base=self.state()["last_chain_seq"])]))
        r = self.decide_with("not", old, "Soap missing (test)")
        self.assertEqual(r["outcome"], "accepted", r)
