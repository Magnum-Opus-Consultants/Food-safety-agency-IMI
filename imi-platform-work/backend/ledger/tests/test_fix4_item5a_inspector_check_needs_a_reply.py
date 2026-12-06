"""Fix batch 4 (19 Nov 2026), item 5a: the twin of Fable part 2 P2-1 for the INSPECTOR's check on site (Fable re-check of 18 Nov,
appendix; fixes-2 agent report section 6: "easy to add the same way if wanted").

The phone offers the inspector's check only at "awaiting check", but the server still COUNTED an inspector's check sent for a round with
no counting reply (only a hand-made message could send one). A counting "not effective" then started a new round with a new due date and
wiped "overdue"; a counting "effective" let the reply, when it came, skip the check of the actual fix. The rule now is the vet's rule
(ledger/0110): the check is stored and flagged 'check_before_reply' and never counts; the database refuses a counting one on its own
(IMIF6, ledger/0130). Nothing is refused to the inspector: the line is stored. Invented people and dates only."""
from django.db import DatabaseError

from ledger.models import NcCheck

from .helpers import raw_sql
from .test_car_a1_raise_details import chain_problems
from .test_car_a8_review_and_close import A8Case


class InspectorCheckNeedsAReplyTests(A8Case):
    def issued_overdue(self):
        n = self.raise_nc(due_on=self.day(-5))["car_number"]
        self.assertEqual(self.issue(n)["outcome"], "accepted")
        self.assertIn("overdue", self.car(n)["flags"])
        return n

    def test_not_effective_without_a_reply_is_stored_flagged_and_starts_no_round(self):
        n = self.issued_overdue()
        r = self.check(n, False, new_due_on=self.day(10))
        self.assertEqual(r["outcome"], "accepted", r)                                # stored, never refused
        line = self.car(n)["checks"][0]
        self.assertFalse(line["counts"])
        self.assertIn("check_before_reply", line["flags"])
        self.assertIn("no reply in this round yet: the check on site does not count", line["flag_texts"])
        c = self.car(n)
        self.assertEqual((c["status"], c["round_no"], c["round_due_on"]), ("issued", 1, self.day(-5)))
        self.assertIn("overdue", c["flags"])                                          # overdue is NOT wiped
        self.assertEqual(NcCheck.objects.count(), 1)
        self.assertEqual(chain_problems(self.rid), [])

    def test_effective_before_the_reply_does_not_let_the_reply_skip_the_check(self):
        n = self.issued_overdue()
        self.check(n, True)
        self.assertFalse(self.car(n)["checks"][0]["counts"])
        self.reply(n)
        self.assertEqual(self.car(n)["status"], "awaiting_check")
        self.assertEqual(self.review(n, self.rm).status_code, 409)

    def test_a_check_at_awaiting_check_still_counts(self):
        n = self.ready_major()
        self.check(n, True)
        line = self.car(n)["checks"][0]
        self.assertTrue(line["counts"])
        self.assertNotIn("check_before_reply", line["flags"])
        self.assertEqual(self.car(n)["status"], "awaiting_review")

    def test_the_database_refuses_a_counting_inspector_check_without_a_reply(self):
        n = self.issued_overdue()
        c = self.car(n)
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_nccheck (check_id, nc_id, record_id, message_id, entered_by_id, effective, note, new_due_on,"
                    " recheck_direction, recheck_result, round_no, counts, flags, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, true,"
                    " '', NULL, '', '', 1, true, '[]', now())", (c["nc_id"], self.rid, self.receipt().pk, self.insp2.pk))
        self.assertEqual(NcCheck.objects.count(), 0)
