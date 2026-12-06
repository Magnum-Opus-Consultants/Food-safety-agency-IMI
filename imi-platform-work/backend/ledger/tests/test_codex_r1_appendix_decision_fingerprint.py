"""Codex round 1, appendix (13 Nov 2026): the decision fingerprint was optional, so a caller that left `phone_facts_hash` out
skipped D2's comparison altogether. The phone always sends it. A MAY now REQUIRES it (without it the comparison with the
server's facts cannot be made). A "may NOT commence" does not (Louis, 13 Nov 2026: a stop is never refused for that reason;
see test_codex_r1_d2_stop_never_refused). Written before the change; the first test failed (a MAY with no hash was accepted)."""
from ledger.models import Decision

from .test_decisions import MorningCase


class DecisionFingerprintRequiredTests(MorningCase):
    def test_a_may_without_the_fingerprint_is_refused_and_nothing_is_recorded(self):
        r = self.send("decision.record", {"verdict": "may", "reasons": ""})[0]
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "facts_hash_required"), r)
        self.assertEqual(Decision.objects.count(), 0)

    def test_a_may_with_an_empty_or_odd_fingerprint_is_refused_too(self):
        for bad in ("", None, 5, ["x"]):
            with self.subTest(bad=bad):
                r = self.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": bad})[0]
                self.assertEqual(r["outcome"], "rejected", r)
        self.assertEqual(Decision.objects.count(), 0)

    def test_a_may_with_the_servers_fingerprint_is_accepted(self):
        r = self.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": self.state()["facts_hash"]})[0]
        self.assertEqual(r["outcome"], "accepted", r)

    def test_a_not_without_a_fingerprint_is_still_accepted(self):
        r = self.send("decision.record", {"verdict": "not", "reasons": "Sterilizer below 82 (test)"})[0]
        self.assertEqual(r["outcome"], "accepted", r)
