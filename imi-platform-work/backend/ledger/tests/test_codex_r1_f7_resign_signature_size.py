"""Codex round 1, finding 7 (13 Nov 2026): the second signature repeated the size-limit defect fixed for the first. Written before the fix.

A finger signature over the general 8 000-character message limit (but under the signature handler's own 300 000) made the
whole sync call answer 413 for morning.resign, while the same signature on morning.close was accepted."""
from ledger.models import MorningResign

from .helpers import msg, results, sync
from .test_one_more_decision import OneMoreDecisionCase
from .test_review_s1_signature_size import signature


class ResignSignatureSizeTests(OneMoreDecisionCase):
    def resign_msg(self, sig, fh=None):
        return msg("morning.resign", self.rid, {"signature_png": sig, "facts_hash": fh or self.state()["facts_hash"]}, form_version=self.v1.pk)

    def after_the_one_more_decision(self):
        self.correct()
        self.assertEqual(self.decide("may")["outcome"], "accepted")

    def test_a_real_finger_signature_signs_again(self):
        self.after_the_one_more_decision()
        res = sync(self, self.insp1, self.dev1, [self.resign_msg(signature(15_000))])          # about 20 000 characters
        self.assertEqual(res.status_code, 200, res.content[:200])
        self.assertEqual(res.json()["results"][0]["outcome"], "accepted", res.json()["results"][0])
        self.assertEqual(MorningResign.objects.count(), 1)

    def test_a_signature_over_the_limit_is_one_rejected_message_not_a_failed_call(self):
        self.after_the_one_more_decision()
        res = sync(self, self.insp1, self.dev1, [self.resign_msg(signature(300_000))])
        self.assertEqual(res.status_code, 200, res.content[:200])
        r = res.json()["results"][0]
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "signature_required"))
        self.assertEqual(MorningResign.objects.count(), 0)

    def test_the_rest_of_the_message_keeps_the_8000_cap(self):
        self.after_the_one_more_decision()
        padded = msg("morning.resign", self.rid, {"signature_png": signature(100), "facts_hash": "0" * 9000}, form_version=self.v1.pk)
        self.assertEqual(sync(self, self.insp1, self.dev1, [padded]).status_code, 413)         # only the signature is exempt
