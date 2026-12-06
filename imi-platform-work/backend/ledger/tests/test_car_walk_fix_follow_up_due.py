"""A15 walk 6 fix (17 Nov 2026): a NOT-ISSUED CAR of an earlier day shows the due date set at its raise (or the inspector's change
before the issue) in the Follow-up box, so the phone can issue it.

Before this fix the Follow-up line carried only the current ROUND's due date, and a CAR not issued has no round yet: the line said
`due_on: None`, so the phone's issue screen (reached from the "issue this CAR" reminder) said "A CAR cannot be issued without the date
it must be corrected" and offered no signature, although the date was set at the raise; typing a different date there would be refused
(`due_date_fixed`). The CARs of the day itself (`cars` in the state) keep the date the issue will carry in the same way. Invented data."""
import datetime
import uuid


from ledger.models import DailyRecord

from .helpers import now_sa, record_id_for
from .test_car_a6_due_change_and_withdrawal import A6Case


class FollowUpDueOfANotIssuedCar(A6Case):
    def setUp(self):
        super().setUp()
        y = now_sa().date() - datetime.timedelta(days=2)
        self.old = DailyRecord.objects.create(record_id=uuid.UUID(record_id_for(self.ab_a, y)), abattoir=self.ab_a, record_date=y,
                                              shift="Shift 1", form_version=self.v1, opened_by=self.insp1)
        self.today_rid, self.rid = self.rid, str(self.old.pk)
        self.raise_due = (now_sa().date() + datetime.timedelta(days=3)).isoformat()
        self.n = self.raise_nc(due_on=self.raise_due)["car_number"]

    def line(self):
        self.rid = self.today_rid
        try:
            return next(c for c in self.state()["follow_up"]["cars"] if c["car_number"] == self.n)
        finally:
            self.rid = str(self.old.pk)

    def test_the_follow_up_line_of_a_not_issued_car_carries_the_due_date_set_at_raise(self):
        line = self.line()
        self.assertEqual(line["status"], "raised")
        self.assertEqual(line["due_on"], self.raise_due)

    def test_the_inspectors_change_before_the_issue_is_the_date_shown(self):
        new = self.later(9)
        r = self.inspector_due(self.n, new)
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(self.line()["due_on"], new)
        self.assertEqual(self.car(self.n)["due_on"], new)          # the CARs of that day show the same date

    def test_the_phone_can_issue_it_with_the_date_shown(self):
        line = self.line()
        r = self.issue(self.n)                                     # no due_on sent: the phone sends none when the date is fixed
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(self.car(self.n)["due_on"], line["due_on"])
