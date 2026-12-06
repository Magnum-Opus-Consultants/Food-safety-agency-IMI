"""Review finding F-S3 (13 Nov 2026): a wrong_abattoir refusal carried the other record's state. Written before the fix; failed."""

from ledger.models import MessageReceipt

from .helpers import entry_msg, open_msg, results, sync
from .test_decisions import MorningCase


class WrongAbattoirLeakTests(MorningCase):
    """F-S3. An inspector of abattoir C who names a record of abattoir A is refused (wrong_abattoir), but the answer
    carried that record's short state (its form version and how many ledger lines it has), and the refusal was filed
    against abattoir A's record."""

    def test_an_entry_for_another_abattoir_gets_no_record_state(self):
        r = results(sync(self, self.insp3, self.dev3, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "no"})]))[0]
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "wrong_abattoir"))
        self.assertNotIn("record_state", r)
        self.assertIsNone(MessageReceipt.objects.get(pk=r["message_id"]).record_id)

    def test_opening_another_abattoirs_day_gets_no_record_state(self):
        r = results(sync(self, self.insp3, self.dev3, [open_msg(self)]))[0]              # abattoir A's day, already open
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "wrong_abattoir"))
        self.assertNotIn("record_state", r)

    def test_the_same_answer_comes_back_on_a_resend(self):
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "no"})
        results(sync(self, self.insp3, self.dev3, [m]))
        again = results(sync(self, self.insp3, self.dev3, [m]))[0]
        self.assertEqual((again["duplicate"], again["reason_code"]), (True, "wrong_abattoir"))
        self.assertNotIn("record_state", again)
