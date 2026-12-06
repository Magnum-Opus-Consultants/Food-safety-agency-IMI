"""Fable review 17 Nov 2026, the cheap P3 items (P3-1 to P3-5). Each needs a hand-made call or an odd start-up today; each is closed
here test-first. P3-6 to P3-9 are left for later (see the agent report). Invented data only."""
import os
import subprocess
import sys
import uuid
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError

from ledger.models import DailyRecord, NcCheck, NcDueChange, NcReview

from .helpers import now_sa, raw_sql, record_id_for
from .test_car_a8_review_and_close import A8Case


class P3_2ReturnedNeedsAReplyTests(A8Case):
    def test_returned_twice_does_not_make_a_round_without_work(self):
        n = self.ready_major()
        self.check(n, True)
        r = self.review(n, self.rm, outcome="returned", text="Not enough (test)", new_due_on=self.day(5))
        self.assertEqual((r.status_code, r.json()["round_no"]), (200, 2))
        r2 = self.review(n, self.rm, outcome="returned", text="Not enough (test)", new_due_on=self.day(5))     # the double click
        self.assertEqual((r2.status_code, r2.json()["reason_code"]), (409, "reply_required"))
        self.assertEqual(self.car(n)["round_no"], 2)

    def test_the_database_refuses_returned_without_a_reply_of_the_current_round(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_ncreview (review_id, nc_id, record_id, message_id, reviewed_by_id, outcome, review_text, round_no,"
                    " new_due_on, accepted_without_check, signature_png, content_hash, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s,"
                    " %s, 'returned', 'x', 1, %s, false, '\\x00', 'h', now())",
                    (self.car(n)["nc_id"], self.rid, self.receipt().pk, self.rm.pk, self.due))
        self.assertEqual(NcReview.objects.count(), 0)
