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


class P3_3CheckBeforeIssueTests(A8Case):
    def test_a_check_before_the_issue_is_stored_and_does_not_count(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        r = self.check(n, False, new_due_on=self.day(9))                   # a hand-made call: the phone offers the check only later
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertFalse(r["counts"])
        self.assertIn("arrived_before_issue", r["flags"])
        self.issue(n)
        c = self.car(n)
        self.assertEqual((c["round_no"], c["status"]), (1, "issued"))      # the CAR starts in round 1, not round 2

    def test_the_database_refuses_a_counting_check_before_the_issue(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_nccheck (check_id, nc_id, record_id, message_id, entered_by_id, effective, note, new_due_on,"
                    " recheck_direction, recheck_result, round_no, counts, flags, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s,"
                    " false, '', %s, '', '', 1, true, '[]', now())", (self.car(n)["nc_id"], self.rid, self.receipt().pk, self.insp1.pk, self.due))
        self.assertEqual(NcCheck.objects.count(), 0)
