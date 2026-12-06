"""Codex round 1, finding 4 (13 Nov 2026): the phone must build what it shows (the latest decision, the instruction, the open holds and
what can be resolved or released) from the SERVER's picture, with its own not-yet-answered actions on top. For that the server's record
state carries what the phone needs to tell "mine, already recorded" from "someone else's": the message number of the decision, its
fingerprint, the area of each open hold, and the message numbers of every decision, resolution, non-conformance, release and close
the server has accepted for the record. Written before the change; failed (no such fields)."""
from ledger.models import Decision

from .test_decisions import MorningCase


class StateForThePhoneTests(MorningCase):
    def test_the_decision_names_its_message_and_its_fingerprint(self):
        r = self.decide("may")
        st = self.state()
        d = Decision.objects.get()
        self.assertEqual(st["decision"]["message_id"], str(d.message_id))
        self.assertEqual(st["decision"]["facts_hash"], d.facts_hash)
        self.assertEqual(st["decision"]["decision_id"], r["decision_id"])

    def test_an_open_hold_names_its_area_and_the_message_that_raised_it(self):
        n = self.nc("Critical", area="Stunning")
        st = self.state()
        h = st["open_holds"][0]
        self.assertEqual((h["area"], h["hold_id"]), ("Stunning", n["hold_id"]))
        self.assertTrue(h["nc_message_id"])

    def test_the_accepted_message_numbers_cover_every_kind_the_phone_overlays(self):
        a = self.nc("Critical")
        hold = self.state()["open_holds"][0]
        self.release(a["hold_id"])
        self.decide("not", "Sterilizer below 82 (test)")
        self.resolve("Fixed (test)")
        self.decide("may")
        ids = set(self.state()["accepted_message_ids"])
        from ledger.models import MessageReceipt
        want = set(str(x) for x in MessageReceipt.objects.filter(record_id=self.rid, outcome="accepted", msg_type__in=[
            "decision.record", "resolution.record", "nc.raise", "line.release"]).values_list("message_id", flat=True))
        self.assertEqual(ids, want)
        self.assertIn(hold["nc_message_id"], ids)
        self.assertEqual(len(ids), 5)           # the Critical, its release, a NOT, its resolution, a MAY

    def test_a_refused_message_is_not_in_the_list(self):
        self.decide("not", "Sterilizer below 82 (test)")
        bad = self.decide("may")                        # needs a resolution: refused
        self.assertEqual(bad["outcome"], "rejected")
        self.assertNotIn(bad["message_id"], self.state()["accepted_message_ids"])
