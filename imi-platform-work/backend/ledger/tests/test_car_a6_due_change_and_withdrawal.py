"""Batch A part 1, item A6 (design addendum 11 v2.5, 2.3 steps 7, 10; P1-8; Louis Q2, Q3 and second sheet answer 3; R5-D1, R5-D2;
brief 12): due date changes and withdrawal with replacement. Invented data only.

Louis, 16 Nov 2026 (answer 3): a CAR can end up in a legal setting, so the withdrawn CAR, its text and its whole history stay as
evidence; every print and register line shows "WITHDRAWN, replaced by CAR ..."; who withdrew it, when and why are recorded and chained."""
import datetime

from django.db import DatabaseError

from ledger.models import NcDueChange, NcWithdrawal, NonConformance
from people.models import Assignment, Person

from .helpers import now_sa, raw_sql
from .test_car_a1_raise_details import chain_problems
from .test_car_a3_issue_and_prints import SIG
from .test_car_a4_receipt_and_reply import A4Case


class A6Case(A4Case):
    def withdraw(self, number, who, kind="to_be_replaced", reason="Wrong area recorded (test)"):
        c = self.car(number)
        self.client.force_login(who.user)
        return self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/withdraw", {"kind": kind, "reason": reason},
                                content_type="application/json")

    def due_change(self, number, who, due, reason="Recipient asked for more time (test)"):
        c = self.car(number)
        self.client.force_login(who.user)
        return self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/due-change", {"due_on": due, "reason": reason},
                                content_type="application/json")

    def inspector_due(self, number, due, reason="Agreed with the abattoir (test)"):
        return self.send("nc.due_change", {"nc_id": self.car(number)["nc_id"], "due_on": due, "reason": reason})[0]

    def later(self, days):
        return (now_sa().date() + datetime.timedelta(days=days)).isoformat()


class A6DueChangeTests(A6Case):
    def test_the_inspector_changes_the_due_date_while_the_day_is_open_and_the_car_not_issued(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.assertEqual(self.inspector_due(n, self.later(14))["outcome"], "accepted")
        self.assertEqual(self.issue(n, due_on=self.due)["reason_code"], "due_date_fixed")   # the changed date is the one issued
        self.assertEqual(self.issue(n)["outcome"], "accepted")
        self.assertEqual(self.car(n)["due_on"], self.later(14))
        self.assertEqual(self.inspector_due(n, self.later(20))["reason_code"], "car_issued")

    def test_the_inspector_change_after_the_morning_is_closed_is_refused(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.decide("may")
        self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})
        self.assertEqual(self.inspector_due(n, self.later(14))["reason_code"], "record_closed")
        with self.assertRaises(DatabaseError):                       # the database refuses it on its own (IMI33)
            raw_sql("INSERT INTO ledger_ncduechange (change_id, nc_id, record_id, message_id, changed_by_id, by_role, round_no, due_on,"
                    " reason, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, 'inspector', 0, %s, 'r', now())",
                    (self.car(n)["nc_id"], self.rid, self.receipt().pk, self.insp1.pk, self.later(14)))

    def test_after_the_issue_the_arm_or_rm_changes_the_current_rounds_due_date(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        self.assertEqual(self.due_change(n, self.arm, self.later(21)).status_code, 200)
        self.assertEqual(self.car(n)["round_due_on"], self.later(21))
        self.assertEqual(self.due_change(n, self.rm, self.later(28)).status_code, 200)
        self.assertEqual(self.car(n)["round_due_on"], self.later(28))
        for who in (self.imi, self.ho, self.insp1, self.rm_s):
            with self.subTest(who=who.login_name):
                self.assertIn(self.due_change(n, who, self.later(30)).status_code, (403, 404))
        self.assertEqual(NcDueChange.objects.count(), 2)


class A6WithdrawalTests(A6Case):
    def test_the_rm_and_the_imi_manager_withdraw_never_the_arm_or_head_office(self):
        a = self.raise_nc(due_on=self.due)["car_number"]
        b = self.raise_nc(due_on=self.due)["car_number"]
        for who in (self.arm, self.ho, self.insp1):
            with self.subTest(who=who.login_name):
                self.assertEqual(self.withdraw(a, who).status_code, 403)
        self.assertEqual(self.withdraw(a, self.rm).status_code, 200)
        self.assertEqual(self.withdraw(b, self.imi, kind="raised_in_error").status_code, 200)
        self.assertEqual(self.withdraw(a, self.imi).json()["reason_code"], "already_withdrawn")
        self.assertEqual(self.car(a)["status"], "withdrawn")

    def test_the_raiser_cannot_withdraw_his_own_car_database(self):
        # an RM who is ALSO an inspector of the abattoir raises a CAR, then tries to withdraw it
        both = Person.create_with_user("rm-insp", "rm-insp (invented)", password=None)
        Assignment.objects.create(person=both, role_id="rm", scope_type="province", scope_value="PN")
        Assignment.objects.create(person=both, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        from people.models import Device
        import uuid as _u
        dev = Device.objects.create(person=both, label="phone rm", token_hash=_u.uuid4().hex + _u.uuid4().hex[:32])
        n = self.raise_nc(due_on=self.due, who=both, dev=dev)["car_number"]
        r = self.withdraw(n, both)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "own_car"))
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_ncwithdrawal (nc_id, record_id, message_id, withdrawn_by_id, kind, reason, status_at_withdrawal,"
                    " recorded_at) VALUES (%s, %s, %s, %s, 'raised_in_error', 'r', 'raised', now())",
                    (self.car(n)["nc_id"], self.rid, self.receipt().pk, both.pk))

    def test_an_fsa_staff_recipient_cannot_withdraw_his_own_car_database(self):
        rmr = Person.create_with_user("rm-recip", "rm-recip (invented)", password=None)
        Assignment.objects.create(person=rmr, role_id="rm", scope_type="province", scope_value="PN")
        n = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(rmr.pk))["car_number"]
        r = self.withdraw(n, rmr)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "own_car"))
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_ncwithdrawal (nc_id, record_id, message_id, withdrawn_by_id, kind, reason, status_at_withdrawal,"
                    " recorded_at) VALUES (%s, %s, %s, %s, 'raised_in_error', 'r', 'raised', now())",
                    (self.car(n)["nc_id"], self.rid, self.receipt().pk, rmr.pk))

    def test_to_be_replaced_without_replacement_shows_awaiting_replacement(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        self.withdraw(n, self.rm)
        c = self.car(n)
        self.assertIn("awaiting_replacement", c["flags"])
        self.assertIn("WITHDRAWN, awaiting replacement", self.print_of(n, self.rm).json()["marks"][0])

    def test_the_replacement_link_shows_both_ways_and_the_withdrawn_car_keeps_its_history(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        self.reply(n)
        self.withdraw(n, self.rm, reason="Wrong level (test)")
        r = self.raise_nc(due_on=self.due, replaces_car_ref=n)
        self.assertEqual((r["outcome"], r["flags"]), ("accepted", []))
        new = r["car_number"]
        old_print = self.print_of(n, self.rm).json()
        self.assertTrue(old_print["marks"][0].startswith(f"WITHDRAWN, replaced by CAR {new}"))
        self.assertIn("Wrong level (test)", old_print["marks"][0])
        self.assertIn("rm1 (invented)", old_print["marks"][0])                      # who withdrew it
        self.assertEqual({x["no"]: x["value"] for x in old_print["lines"]}["CA10"], "Invented root cause (test)")   # history kept
        self.assertIn(f"Replaces CAR {n}", self.print_of(new, self.rm).json()["marks"])
        rows = {x["N2"]: x for x in self.register(self.rm).json()["rows"]}
        self.assertEqual((rows[n]["replaced_by"], rows[new]["replaces"], rows[n]["N6"]), (new, n, "Withdrawn"))
        self.assertNotIn("awaiting_replacement", self.car(n)["flags"])
        r2 = self.raise_nc(due_on=self.due, replaces_car_ref=n)                    # a second replacement: stored and flagged
        self.assertEqual((r2["outcome"], r2["flags"]), ("accepted", ["replaces_already_replaced"]))
        self.assertEqual(chain_problems(self.rid), [])

    def test_a_bad_replacement_reference_is_stored_and_flagged(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        e = self.raise_nc(due_on=self.due)["car_number"]
        self.withdraw(e, self.rm, kind="raised_in_error")
        self.assertIn("replaces_not_to_be_replaced", self.raise_nc(replaces_car_ref=n)["flags"])     # not withdrawn
        self.assertIn("replaces_not_to_be_replaced", self.raise_nc(replaces_car_ref=e)["flags"])     # raised in error
        self.assertIn("replaces_unknown", self.raise_nc(replaces_car_ref="NOPE")["flags"])

    def test_a_reply_arriving_after_withdrawal_is_stored_and_flagged_and_the_car_stays_withdrawn(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        self.withdraw(n, self.rm, kind="raised_in_error")
        r = self.reply(n)
        self.assertEqual(r["outcome"], "accepted")
        self.assertFalse(r["counts"])
        self.assertIn("arrived_after_withdrawn", r["flags"])
        self.assertEqual(self.car(n)["status"], "withdrawn")

    def test_a_withdrawn_car_is_not_issued(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.withdraw(n, self.rm, kind="raised_in_error")
        self.assertEqual(self.issue(n)["reason_code"], "car_withdrawn")

    def test_a_withdrawal_needs_a_reason_and_a_kind(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.assertEqual(self.withdraw(n, self.rm, reason=" ").status_code, 422)
        self.assertEqual(self.withdraw(n, self.rm, kind="oops").status_code, 422)
        self.assertEqual(NcWithdrawal.objects.count(), 0)

    def test_withdrawal_rows_are_append_only(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.withdraw(n, self.rm)
        for sql in ("UPDATE ledger_ncwithdrawal SET reason = 'x'", "DELETE FROM ledger_ncwithdrawal"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                raw_sql(sql)
        self.assertEqual(NonConformance.objects.filter(car_number=n).count(), 1)   # nothing of the CAR is deleted
