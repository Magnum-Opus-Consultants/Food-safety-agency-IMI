"""Batch A part 1, item A8 (design addendum 11 v2.5, 2.3 steps 6, 11, 2.3.1, 2.4; D2 + Q1, Q4, R5-D1; brief 12): the office review and
close without reply. Louis's second sheet (16 Nov 2026): answer 1, a CAR directed at FSA staff is closed only by the regional manager in
scope or the IMI manager (not head office, not the ARM), never the person himself, and at a one-inspector abattoir it may be accepted
without an on-site check with a written reason; answer 2, close without reply by the RM, head office or IMI manager, never the raiser,
reason on the register. Invented data only."""
from django.db import DatabaseError

from ledger.models import NcReview
from people.models import Assignment, Device, Person

from .helpers import raw_sql
from .test_car_a1_raise_details import chain_problems
from .test_car_a3_issue_and_prints import SIG
from .test_car_a7_check_on_site import A7Case

import uuid as _uuid


class A8Case(A7Case):
    def setUp(self):
        super().setUp()
        self.ho2 = self.ho

    def review(self, number, who, outcome="accepted", text="Fix seen and accepted (test)", **extra):
        c = self.car(number)
        self.client.force_login(who.user)
        body = {"outcome": outcome, "text": text, "signature_png": SIG, **extra}
        return self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/review", body, content_type="application/json")

    def ready_major(self, **raise_extra):
        n = self.raise_nc(due_on=self.due, **raise_extra)["car_number"]
        self.issue(n, **({"recipient_type": raise_extra["recipient_type"], "recipient": "inspector",
                         "recipient_person_id": raise_extra.get("recipient_person_id")} if raise_extra.get("recipient_type") else {}))
        self.reply(n)
        return n

    def withdraw(self, number, who, kind="to_be_replaced", reason="Wrong level (test)"):
        c = self.car(number)
        self.client.force_login(who.user)
        return self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/withdraw", {"kind": kind, "reason": reason},
                                content_type="application/json")


class A8ReviewTests(A8Case):
    def test_a_major_without_an_effective_check_cannot_be_accepted_a_minor_can(self):
        n = self.ready_major()
        r = self.review(n, self.arm)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "check_required"))
        m = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(m)
        self.reply(m)
        self.assertEqual(self.review(m, self.arm).status_code, 200)
        self.assertEqual(self.car(m)["status"], "closed")
        self.assertEqual(next(x for x in self.register(self.rm).json()["rows"] if x["N2"] == m)["N6"], "Yes")
        self.check(n, True)
        self.assertEqual(self.review(n, self.ho).status_code, 200)
        self.assertEqual(self.car(n)["status"], "closed")

    def test_the_imi_manager_reviews_but_never_a_car_he_raised(self):
        n = self.ready_major()
        self.check(n, True)
        self.assertEqual(self.review(n, self.imi).status_code, 200)
        # an IMI manager who is also an inspector raises a CAR and may not review it (database)
        Assignment.objects.create(person=self.imi, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        dev = Device.objects.create(person=self.imi, label="phone imi", token_hash=_uuid.uuid4().hex + _uuid.uuid4().hex[:32])
        own = self.raise_nc(level="Minor", due_on=self.due, who=self.imi, dev=dev)["car_number"]
        self.issue(own)
        self.reply(own)
        r = self.review(own, self.imi)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "own_car"))

    def test_the_raiser_as_reviewer_is_refused_by_direct_sql(self):
        n = self.ready_major()
        self.check(n, True)
        rm_insp = Person.create_with_user("rm-i2", "rm-i2 (invented)", password=None)
        Assignment.objects.create(person=rm_insp, role_id="rm", scope_type="province", scope_value="PN")
        with self.assertRaises(DatabaseError):            # the raiser (insp1) has no review permission at all
            raw_sql("INSERT INTO ledger_ncreview (review_id, nc_id, record_id, message_id, reviewed_by_id, outcome, review_text, round_no,"
                    " accepted_without_check, signature_png, content_hash, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, 'accepted',"
                    " '', 1, false, '\\x00', 'h', now())", (self.car(n)["nc_id"], self.rid, self.receipt().pk, self.insp1.pk))
        Assignment.objects.create(person=self.insp1, role_id="rm", scope_type="province", scope_value="PN")   # now an RM as well
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_ncreview (review_id, nc_id, record_id, message_id, reviewed_by_id, outcome, review_text, round_no,"
                    " accepted_without_check, signature_png, content_hash, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, 'accepted',"
                    " '', 1, false, '\\x00', 'h', now())", (self.car(n)["nc_id"], self.rid, self.receipt().pk, self.insp1.pk))

    def test_review_with_only_an_earlier_round_reply_is_refused(self):
        n = self.ready_major()
        self.check(n, False, new_due_on=self.day(5))                         # round 2; the round-1 reply no longer counts
        r = self.review(n, self.rm)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "reply_required"))

    def test_returned_then_no_reply_is_overdue_again(self):
        n = self.ready_major()
        self.check(n, True)
        r = self.review(n, self.rm, outcome="returned", text="Root cause not addressed (test)", new_due_on=self.day(-1))
        self.assertEqual((r.status_code, r.json()["round_no"]), (200, 2))
        c = self.car(n)
        self.assertEqual(c["status"], "issued")
        self.assertIn("overdue", c["flags"])
        self.assertEqual(self.review(n, self.rm, outcome="returned", text="").status_code, 422)

    def test_reply_1_checked_returned_reply_2_needs_a_new_check(self):
        n = self.ready_major()
        self.check(n, True)
        self.review(n, self.rm, outcome="returned", text="Not enough (test)", new_due_on=self.day(5))
        late = self.reply(n, round_no=1)                                    # a round-1 reply after the return does not count
        self.assertFalse(late["counts"])
        self.reply(n, round_no=2)
        self.assertEqual(self.car(n)["status"], "awaiting_check")
        self.assertEqual(self.review(n, self.rm).json()["reason_code"], "check_required")
        self.check(n, True, round_no=2)
        self.assertEqual(self.review(n, self.rm).status_code, 200)

    def test_a_reply_after_close_is_stored_and_flagged_and_the_car_stays_closed(self):
        n = self.ready_major()
        self.check(n, True)
        self.review(n, self.rm)
        r = self.reply(n)
        self.assertEqual(r["outcome"], "accepted")
        self.assertIn("arrived_after_closed", r["flags"])
        self.assertFalse(r["counts"])
        self.assertEqual(self.car(n)["status"], "closed")
        self.assertEqual(self.review(n, self.rm).json()["reason_code"], "car_closed")

    def test_a_closed_car_can_be_withdrawn_by_the_rm_or_imi_manager_and_keeps_its_whole_history(self):
        n = self.ready_major()
        self.check(n, True)
        self.review(n, self.rm)
        self.assertEqual(self.withdraw(n, self.arm).status_code, 403)
        self.assertEqual(self.withdraw(n, self.imi).status_code, 200)
        c = self.car(n)
        self.assertEqual(c["status"], "withdrawn")
        self.assertEqual((len(c["replies"]), len(c["checks"]), len(c["reviews"])), (1, 1, 1))     # nothing lost
        p = self.print_of(n, self.rm).json()
        self.assertTrue(p["marks"][0].startswith("WITHDRAWN"))
        self.assertTrue({x["no"]: x["value"] for x in p["lines"]}["CA14"].startswith("Accepted"))
        self.assertEqual(chain_problems(self.rid), [])


class A8CloseWithoutReplyTests(A8Case):
    def test_close_without_reply_needs_a_reason_shows_on_the_register_and_is_never_the_raisers(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n, recipient_type="supplier", recipient="Invented Feed Co")
        self.assertEqual(self.review(n, self.rm, outcome="closed_no_reply", text="").status_code, 422)
        self.assertEqual(self.review(n, self.arm, outcome="closed_no_reply", text="Gone (test)").status_code, 403)   # ARM may not
        self.assertEqual(self.review(n, self.ho, outcome="closed_no_reply", text="Supplier closed down (test)").status_code, 200)
        row = next(x for x in self.register(self.rm).json()["rows"] if x["N2"] == n)
        self.assertEqual(row["N6"], "Yes (closed without reply)")
        self.assertIn("Closed without reply: Supplier closed down (test)", row["N7"])
        self.assertIn("closed without reply", self.print_of(n, self.rm).json()["marks"])

    def test_close_without_reply_by_the_raiser_is_refused(self):
        Assignment.objects.create(person=self.insp1, role_id="rm", scope_type="province", scope_value="PN")
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.issue(n)
        r = self.review(n, self.insp1, outcome="closed_no_reply", text="Gone (test)")
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "own_car"))


class A8FsaStaffTests(A8Case):
    def staff_car(self, level="Major"):
        n = self.raise_nc(level=level, due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))["car_number"]
        self.issue(n, recipient_type="fsa_staff", recipient="inspector", recipient_person_id=str(self.insp2.pk))
        self.reply(n)
        return n

    def test_only_the_rm_in_scope_or_the_imi_manager_close_an_fsa_staff_car(self):
        n = self.staff_car(level="Minor")
        for who in (self.arm, self.ho):
            with self.subTest(who=who.login_name):
                r = self.review(n, who)
                self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "not_permitted"))
        self.assertEqual(self.review(n, self.rm_s).status_code, 403)           # another province's RM: not in scope
        self.assertEqual(self.review(n, self.rm).status_code, 200)

    def test_the_fsa_staff_recipient_never_reviews_or_closes_his_own_car(self):
        Assignment.objects.create(person=self.insp2, role_id="rm", scope_type="province", scope_value="PN")
        n = self.staff_car(level="Minor")
        for outcome, text in (("accepted", ""), ("closed_no_reply", "x (test)")):
            with self.subTest(outcome=outcome):
                r = self.review(n, self.insp2, outcome=outcome, text=text)
                self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "own_car"))
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_ncreview (review_id, nc_id, record_id, message_id, reviewed_by_id, outcome, review_text, round_no,"
                    " accepted_without_check, signature_png, content_hash, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s,"
                    " 'closed_no_reply', 'x', 1, false, '\\x00', 'h', now())", (self.car(n)["nc_id"], self.rid, self.receipt().pk, self.insp2.pk))
        self.assertEqual(NcReview.objects.count(), 0)

    def test_an_fsa_staff_major_may_be_accepted_without_on_site_check_with_a_reason_and_shows_the_mark(self):
        n = self.staff_car()
        self.assertEqual(self.review(n, self.rm, accepted_without_check=True, text="").status_code, 422)
        self.assertEqual(self.review(n, self.rm, accepted_without_check=True, text="One-inspector abattoir; vet page is part 2 (test)").status_code, 200)
        self.assertIn("accepted without on-site check", self.print_of(n, self.rm).json()["marks"])
        a = self.ready_major()                                               # an abattoir CAR: never without the check
        self.assertEqual(self.review(a, self.rm, accepted_without_check=True, text="x (test)").json()["reason_code"], "check_required")
