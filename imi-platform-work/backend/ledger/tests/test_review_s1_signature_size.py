"""Review finding F-S1 (13 Nov 2026): a real finger signature made the whole sync call answer 413. Written before the fix; failed."""
import base64
import os

from .helpers import entry_msg, msg, results, sync
from .test_decisions import MorningCase


PNG_HEAD = b"\x89PNG\r\n\x1a\n"


def signature(n_bytes):
    return "data:image/png;base64," + base64.b64encode(PNG_HEAD + os.urandom(n_bytes)).decode()


class BigSignatureTests(MorningCase):
    """F-S1. The close accepts a signature up to 300 000 characters (corrections.MAX_SIGNATURE), but the call's
    per-message size cap (8 000) refused the WHOLE call with 413 long before that: the phone then moved every message of
    that call to its needs-attention list and showed the Morning as closed while the server had not closed it."""

    def close_msg(self, sig):
        return msg("morning.close", self.rid, {"signature_png": sig, "facts_hash": self.state()["facts_hash"]}, form_version=self.v1.pk)

    def test_a_real_finger_signature_closes_the_morning(self):
        self.decide("may")
        res = sync(self, self.insp1, self.dev1, [self.close_msg(signature(15_000))])      # about 20 000 characters
        self.assertEqual(res.status_code, 200, res.content[:200])
        self.assertEqual(res.json()["results"][0]["outcome"], "accepted", res.json()["results"][0])
        self.assertTrue(self.state()["closed"])

    def test_a_signature_over_the_limit_is_one_rejected_message_not_a_failed_call(self):
        self.decide("may")
        res = sync(self, self.insp1, self.dev1, [self.close_msg(signature(300_000)),     # the Production payload (spec 29 Nov 2026)
                                                 entry_msg(self, self.rid, "prod.count", 101, {"data": {"line": 1, "species": "Cattle", "head": 5}})])
        self.assertEqual(res.status_code, 200, res.content[:200])
        rs = res.json()["results"]
        self.assertEqual((rs[0]["outcome"], rs[0]["reason_code"]), ("rejected", "signature_required"))
        self.assertEqual(rs[1]["outcome"], "accepted")                                   # the rest of the call is not lost
        self.assertFalse(self.state()["closed"])

    def test_every_other_message_keeps_the_8000_cap(self):
        big = entry_msg(self, self.rid, "prod.count", 1, {"value": "5", "answer": "x" * 9000})
        self.assertEqual(sync(self, self.insp1, self.dev1, [big]).status_code, 413)
        padded = msg("morning.close", self.rid, {"signature_png": signature(100), "facts_hash": "0" * 9000}, form_version=self.v1.pk)
        self.assertEqual(sync(self, self.insp1, self.dev1, [padded]).status_code, 413)   # only the signature is exempt
