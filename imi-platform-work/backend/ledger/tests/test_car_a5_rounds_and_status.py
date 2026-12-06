"""Batch A part 1, item A5 (design addendum 11 v2.5, 2.4, 2.7; N3, N4, B4; brief 12): round 1, statuses, overdue, "raised, not issued",
the Follow-up box. Overdue from the day after the due date by the SOUTH AFRICAN calendar date (D6). Invented dates only."""
import datetime
import uuid

from ledger import car
from ledger.models import DailyRecord, NonConformance

from .helpers import SA, now_sa, record_id_for
from .test_car_a3_issue_and_prints import SIG
from .test_car_a4_receipt_and_reply import A4Case


def sa(y, m, d, hh, mm):
    return datetime.datetime(y, m, d, hh, mm, tzinfo=SA)


class A5StatusTests(A4Case):
    def past(self, days):
        return (now_sa().date() - datetime.timedelta(days=days)).isoformat()

    def test_issued_with_no_reply_after_the_due_date_is_overdue_for_each_recipient_type(self):
        for rtype in ("abattoir", "supplier", "service_provider", "fsa_staff"):
            with self.subTest(rtype=rtype):
                extra = {"recipient_person_id": str(self.insp2.pk)} if rtype == "fsa_staff" else {}
                n = self.raise_nc(due_on=self.past(2), recipient_type=rtype, **extra)["car_number"]
                self.assertEqual(self.issue(n, recipient_type=rtype, recipient="" if rtype == "abattoir" else "Invented (test)",
                                            **extra)["outcome"], "accepted")
                c = self.car(n)
                self.assertEqual(c["status"], "issued")
                self.assertIn("overdue", c["flags"])
                self.assertEqual(c["days_overdue"], 2)
                self.assertIn("OVERDUE 2 day(s)", c["flag_texts"])
                self.reply(n)
                c = self.car(n)
                self.assertNotIn("overdue", c["flags"])                     # a reply in the current round ends "overdue"
                self.assertEqual(c["status"], "awaiting_check")             # Major: the check on site comes next (D3)

    def test_the_south_african_midnight_boundary(self):
        n = self.raise_nc(due_on="2027-01-10")["car_number"]
        self.issue(n)
        nc = NonConformance.objects.get(car_number=n)
        self.assertNotIn("overdue", car.car_status(nc, now=sa(2027, 1, 10, 23, 59))["flags"])
        self.assertIn("overdue", car.car_status(nc, now=sa(2027, 1, 11, 0, 0))["flags"])
        # 00:00 SAST is 22:00 the day before in UTC: the SOUTH AFRICAN date counts
        self.assertIn("overdue", car.car_status(nc, now=datetime.datetime(2027, 1, 10, 22, 0, tzinfo=datetime.timezone.utc))["flags"])
        self.assertNotIn("overdue", car.car_status(nc, now=datetime.datetime(2027, 1, 10, 21, 59, tzinfo=datetime.timezone.utc))["flags"])

    def test_a_reply_for_a_later_round_or_an_earlier_one_is_stored_flagged_and_does_not_count(self):
        n = self.raise_nc(due_on=self.past(1))["car_number"]
        self.issue(n)
        r = self.reply(n, round_no=2)                                        # the current round is 1
        self.assertEqual(r["outcome"], "accepted")
        self.assertFalse(r["counts"])
        self.assertIn("round_number_not_known", r["flags"])
        c = self.car(n)
        self.assertEqual(c["status"], "issued")
        self.assertIn("overdue", c["flags"])                                 # it does not stop the CAR being overdue
        self.assertIn("late_arrival", c["flags"])                            # shown to the regional manager

    def test_a_minor_with_a_reply_awaits_the_office_review(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(n)
        self.reply(n)
        self.assertEqual(self.car(n)["status"], "awaiting_review")

    def test_raised_not_issued_counts_days_and_turns_red_on_the_2nd_calendar_day(self):
        n = self.raise_nc()["car_number"]
        nc = NonConformance.objects.get(car_number=n)
        d0 = nc.raised_at.astimezone(SA)
        s0 = car.car_status(nc, now=d0)
        self.assertEqual((s0["status"], s0["not_issued_days"], s0["status_text"]), ("raised", 0, "raised, not issued, 0 day(s)"))
        self.assertNotIn("not_issued_reminder", car.car_status(nc, now=d0 + datetime.timedelta(days=1))["flags"])
        s2 = car.car_status(nc, now=d0 + datetime.timedelta(days=2))
        self.assertIn("not_issued_reminder", s2["flags"])
        self.assertNotIn("overdue", s2["flags"])                             # no round yet: never overdue (N4)

    def test_a_raise_date_flag_shows_date_to_be_checked(self):
        n = self.raise_nc(observed_on=(now_sa().date() + datetime.timedelta(days=2)).isoformat(), due_on=self.due)["car_number"]
        self.assertIn("date_to_be_checked", self.car(n)["flags"])


class A5FollowUpBoxTests(A4Case):
    def setUp(self):
        super().setUp()
        y = now_sa().date() - datetime.timedelta(days=3)
        self.old = DailyRecord.objects.create(record_id=uuid.UUID(record_id_for(self.ab_a, y)), abattoir=self.ab_a, record_date=y,
                                              shift="Shift 1", form_version=self.v1, opened_by=self.insp1)
        self.today_rid = self.rid
        self.rid = str(self.old.pk)                                          # raise on the earlier day
        self.old_n = self.raise_nc(due_on=(y + datetime.timedelta(days=1)).isoformat(), recipient_type="fsa_staff",
                                   recipient_person_id=str(self.insp2.pk), recipient="inspector")["car_number"]
        self.closed_n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.rid = self.today_rid

    def box(self):
        return self.state()["follow_up"]

    def test_the_box_lists_earlier_days_cars_with_the_recipient_type_only(self):
        b = self.box()
        self.assertTrue(b["not_part_of_signed_morning"])
        nums = [c["car_number"] for c in b["cars"]]
        self.assertEqual(nums, [self.old_n, self.closed_n])
        line = b["cars"][0]
        self.assertEqual(line["recipient_type_label"], "FSA staff")
        self.assertNotIn("insp2", str(b))                                    # never a person's name
        self.assertEqual(line["status"], "raised")                           # raised (today, on the earlier day's record), not issued
        self.assertTrue(line["status_text"].startswith("raised, not issued"))

    def test_a_follow_up_change_does_not_make_the_morning_out_of_date(self):
        self.decide("may")
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]["outcome"], "accepted")
        before = self.state()
        rep_before = self.report().json()
        self.rid = str(self.old.pk)
        self.assertEqual(self.issue(self.old_n, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk),
                                    recipient="inspector")["outcome"], "accepted")
        self.assertEqual(self.reply(self.old_n)["outcome"], "accepted")
        self.rid = self.today_rid
        after = self.state()
        self.assertEqual((after["facts_hash"], after["morning_state"], after["out_of_date"]), (before["facts_hash"], before["morning_state"], False))
        rep = self.report()
        self.assertEqual(rep.status_code, 200)                               # the report is not withheld
        box = rep.json()["follow_up_box"]
        self.assertTrue(box["not_part_of_signed_morning"])
        line = next(c for c in box["cars"] if c["car_number"] == self.old_n)
        self.assertNotEqual(line["status"], next(c for c in rep_before["follow_up_box"]["cars"] if c["car_number"] == self.old_n)["status"])
        self.assertEqual(line["mark"], "entered by the inspector for the recipient (FSA staff)")
