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


class P3_1ReplacementWithinTheAbattoirTests(A8Case):
    def test_a_replacement_naming_another_abattoirs_car_is_flagged_unknown_and_links_nothing(self):
        a = self.ready_major()
        self.assertEqual(self.withdraw(a, self.rm).status_code, 200)          # abattoir A's CAR, withdrawn "to be replaced"
        rid_c = record_id_for(self.ab_c, now_sa().date())
        DailyRecord.objects.create(record_id=uuid.UUID(rid_c), abattoir=self.ab_c, record_date=now_sa().date(), shift="Shift 1",
                                   form_version=self.v1, opened_by=self.insp3)
        self.rid = rid_c
        r = self.raise_nc(who=self.insp3, dev=self.dev3, replaces_car_ref=a)        # a hand-made call at abattoir C naming A's CAR
        self.assertEqual(r["outcome"], "accepted", r)                               # stored, never refused (R5-D2a)
        self.assertIn("replaces_unknown", r["flags"])
        self.rid = record_id_for(self.ab_a, now_sa().date())
        c = self.car(a)
        self.assertEqual(c["status"], "withdrawn")
        self.assertIn("awaiting_replacement", c["flags"])                           # A's CAR is NOT "replaced by" C's number
        row = next(x for x in self.register(self.rm).json()["rows"] if x["N2"] == a)
        self.assertIsNone(row["replaced_by"])

    def test_a_replacement_within_the_abattoir_still_links(self):
        a = self.ready_major()
        self.withdraw(a, self.rm)
        r = self.raise_nc(replaces_car_ref=a)
        self.assertNotIn("replaces_unknown", r["flags"])
        self.assertNotIn("awaiting_replacement", self.car(a)["flags"])
