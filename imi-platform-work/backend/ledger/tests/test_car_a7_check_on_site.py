"""Batch A part 1, item A7 (design addendum 11 v2.5, 2.3 step 5, 2.4; D3, P1-4, N6d, R5-D1; brief 12): the inspector's check on site.
"Not effective" carries a new due date and starts round 2; only the current round counts. Invented dates only."""
import datetime

from django.db import DatabaseError

from ledger import car
from ledger.models import NcCheck, NonConformance

from .helpers import now_sa, raw_sql
from .test_car_a1_raise_details import chain_problems
from .test_car_a4_receipt_and_reply import A4Case


class A7Case(A4Case):
    def check(self, number, effective, who=None, dev=None, **extra):
        p = {"nc_id": self.car(number)["nc_id"], "effective": effective, "note": "Seen on site (test)"}
        p.update(extra)
        return self.send("nc.check", p, who=who, dev=dev)[0]

    def day(self, n):
        return (now_sa().date() + datetime.timedelta(days=n)).isoformat()


class A7CheckTests(A7Case):
    def test_an_effective_check_moves_a_major_to_awaiting_review(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        self.reply(n)
        self.assertEqual(self.car(n)["status"], "awaiting_check")
        r = self.check(n, True)
        self.assertEqual((r["outcome"], r["counts"]), ("accepted", True))
        self.assertEqual(self.car(n)["status"], "awaiting_review")
        self.assertIn("effective: Yes", self.register(self.rm).json()["rows"][0]["N9"])

    def test_not_effective_starts_round_2_with_its_due_date_and_it_is_overdue_again_without_a_round_2_reply(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        self.reply(n)
        r = self.check(n, False, new_due_on=self.day(-1))                    # a new due date already past: overdue at once
        self.assertEqual((r["outcome"], r["round_no"]), ("accepted", 2))
        c = self.car(n)
        self.assertEqual((c["status"], c["round_due_on"]), ("issued", self.day(-1)))
        self.assertIn("overdue", c["flags"])
        nc = NonConformance.objects.get(car_number=n)
        self.assertEqual([x["no"] for x in car.rounds(nc)], [1, 2])
        r2 = self.reply(n, round_no=2)
        self.assertTrue(r2["counts"])
        c = self.car(n)
        self.assertEqual(c["status"], "awaiting_check")                      # the round-1 check never counts in round 2
        self.assertNotIn("overdue", c["flags"])

    def test_a_round_1_reply_arriving_after_not_effective_is_stored_flagged_and_does_not_count(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        self.reply(n)
        self.check(n, False, new_due_on=self.day(5))
        late = self.reply(n, round_no=1)                                     # typed offline in round 1
        self.assertEqual(late["outcome"], "accepted")
        self.assertFalse(late["counts"])
        self.assertIn("typed_for_an_earlier_round", late["flags"])
        self.assertEqual(self.car(n)["status"], "issued")

    def test_the_server_refuses_a_malformed_not_effective_without_a_due_date(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        self.assertEqual(self.check(n, False)["reason_code"], "due_date_required")
        self.assertEqual(self.check(n, "no", new_due_on=self.day(5))["reason_code"], "malformed")
        self.assertEqual(NcCheck.objects.count(), 0)

    def test_a_check_by_the_fsa_staff_recipient_on_his_own_car_does_not_count(self):
        n = self.raised_and_issued("fsa_staff", person=self.insp2)
        self.reply(n)
        r = self.check(n, True, who=self.insp2, dev=self.dev2)
        self.assertEqual(r["outcome"], "accepted")
        self.assertFalse(r["counts"])
        self.assertIn("typed_by_recipient", r["flags"])
        self.assertEqual(self.car(n)["status"], "awaiting_check")

    def test_a_recheck_reading_is_judged_against_its_limit(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        r = self.check(n, True, recheck_value="83", recheck_limit="82", recheck_direction="min")
        self.assertEqual(r["recheck_result"], "ok")
        r = self.check(n, False, new_due_on=self.day(3), recheck_value="80", recheck_limit="82", recheck_direction="min")
        self.assertEqual(r["recheck_result"], "out")

    def test_the_database_holds_the_check_rules(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)          # CHANGED ON PURPOSE (Fable P3-3, ledger/0092): a COUNTING check needs an issued CAR
        self.reply(n)          # CHANGED ON PURPOSE (fix batch 4 item 5a, ledger/0130): ... and a counting reply in its round
        nc_id = self.car(n)["nc_id"]
        base = ("INSERT INTO ledger_nccheck (check_id, nc_id, record_id, message_id, entered_by_id, effective, note, new_due_on,"
                " recheck_direction, recheck_result, round_no, counts, flags, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, '', %s,"
                " '', '', 1, true, '[]', now())")
        for who, eff, due in ((self.insp1, False, None), (self.rm, True, None), (self.insp3, True, None)):
            with self.subTest(who=who.login_name, eff=eff), self.assertRaises(DatabaseError):
                raw_sql(base, (nc_id, self.rid, self.receipt().pk, who.pk, eff, due))
        raw_sql(base, (nc_id, self.rid, self.receipt().pk, self.insp2.pk, True, None))
        for sql in ("UPDATE ledger_nccheck SET effective = false", "DELETE FROM ledger_nccheck"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                raw_sql(sql)
        self.assertEqual(chain_problems(self.rid), [])
