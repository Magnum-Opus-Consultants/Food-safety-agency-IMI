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


class P3_4NoDueChangeOnAClosedCarTests(A8Case):
    def due_change(self, n, who, due):
        c = self.car(n)
        self.client.force_login(who.user)
        return self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/due-change", {"due_on": due, "reason": "x (test)"},
                                content_type="application/json")

    def test_a_manager_due_date_change_on_a_closed_car_is_refused(self):
        n = self.raise_nc(level="Minor", due_on=self.day(-3))["car_number"]
        self.issue(n)
        self.reply(n, corrected_on=self.day(0))                               # corrected late
        self.assertEqual(self.review(n, self.rm).status_code, 200)
        self.assertIn("closed_late", self.car(n)["flags"])
        r = self.due_change(n, self.arm, self.day(30))
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "car_closed"))
        self.assertIn("closed_late", self.car(n)["flags"])                    # "closed late" cannot be wiped by a later due date
        self.assertEqual(NcDueChange.objects.count(), 0)

    def test_the_database_refuses_it_too(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(n)
        self.reply(n)
        self.review(n, self.rm)
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_ncduechange (change_id, nc_id, record_id, message_id, changed_by_id, by_role, round_no, due_on, reason,"
                    " recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, 'manager', 1, %s, 'x', now())",
                    (self.car(n)["nc_id"], self.rid, self.receipt().pk, self.arm.pk, self.day(30)))
