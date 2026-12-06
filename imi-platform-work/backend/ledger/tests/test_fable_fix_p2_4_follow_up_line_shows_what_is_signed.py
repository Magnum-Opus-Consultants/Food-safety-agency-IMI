"""Fable review 17 Nov 2026, P2-4: a CAR of an earlier day issued from the Follow-up box must SHOW everything its signature covers.

The issue screen's card ("You sign exactly the CAR shown above") reads immediate action, regulation quoted and "observed on" from the
line it was opened from; the signed fingerprint (`car_hash`) covers all three. A Follow-up box line lacked them, so the card showed no
immediate action, no regulation and "Observed on: the record date" while the server accepted the signature. Now the line carries
`immediate_action`, `clause` and `observed_on`, exactly as the day's own CAR list does. The recipient stays TYPE only in the box (2.7;
the A15 walk checks it): no name of any kind, not even a supplier's (it is typed at issue, on screen, and not in the fingerprint). The
box stays outside the signed Morning and costs no extra database question (test_followup_box_speed). Invented data only."""
import datetime

from ledger import car
from ledger.models import NonConformance

from .test_followup_box_speed import FollowUpSpeedCase


class FollowUpLineShowsWhatIsSignedTests(FollowUpSpeedCase):
    def test_the_line_carries_every_signed_line_and_never_a_recipient_name(self):
        self.on_old_day()
        obs = (self.y - datetime.timedelta(days=2)).isoformat()
        n = self.raise_nc(due_on=self.due, observed_on=obs, clause="Reg 41(3) (invented)", recipient_type="supplier",
                          recipient="Invented Supplier, driver")["car_number"]
        s = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk),
                          recipient="Secret Staffname (invented)")["car_number"]
        self.on_today()
        box = {c["car_number"]: c for c in self.state()["follow_up"]["cars"]}
        line = box[n]
        self.assertEqual((line["immediate_action"], line["clause"], line["observed_on"]), ("Invented action (test)", "Reg 41(3) (invented)", obs))
        self.assertNotIn("recipient", line)                                 # type only in the box (2.7)
        self.assertNotIn("Invented Supplier", str(line))
        fixed = car.car_fixed_lines(NonConformance.objects.get(car_number=n))
        for k in ("immediate_action", "clause", "observed_on"):
            self.assertEqual(line[k], fixed[k], k)
        self.assertEqual(line["car_hash"], car.sha(fixed))
        self.assertNotIn("Secret Staffname", str(box[s]))

    def test_the_line_shows_the_same_as_the_days_own_car_list(self):
        self.on_old_day()
        n = self.raise_nc(due_on=self.due, observed_on=self.y.isoformat(), clause="c (test)")["car_number"]
        own = self.car(n)                                                  # the CAR in its own day's list
        self.on_today()
        line = next(c for c in self.state()["follow_up"]["cars"] if c["car_number"] == n)
        for k in ("immediate_action", "clause", "observed_on", "car_hash", "due_on"):
            self.assertEqual(line[k], own[k], k)
