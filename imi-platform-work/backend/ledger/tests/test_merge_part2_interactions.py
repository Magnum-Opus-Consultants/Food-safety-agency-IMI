"""Batch A part 2 integration (18 Nov 2026): rules of one branch that another branch's screen or job must respect. Each part-2 agent built
from fe1902b alone, so none could test against the others. A9's ruling (addendum 11, 2.5) is "the corrected level counts everywhere":
- A14: the vet's list of CARs to check on site (Major and Critical only) must read the CORRECTED level and wording;
- A12: the day-3 alerts to the regional manager must name the CORRECTED level and area;
- Fable P2-4 (on the fix branch): the Follow-up box line must show what the signature covers, and after an A9 correction that is the
  corrected wording.
Invented data only."""
from alerts.day3 import run_day3_alerts
from alerts.tests.test_a12_day3_alerts import A12Case
from ledger import car
from ledger.models import NonConformance

from .test_car_a9_rm_correction import A9Case
from .test_car_a14_vet_check import A14Case
from .test_followup_box_speed import FollowUpSpeedCase


class InteractionCase(A9Case, A14Case, A12Case):
    pass


class VetListReadsTheCorrectedLevelTests(InteractionCase):
    def test_a_minor_corrected_to_major_is_on_the_vets_list_with_the_new_wording(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(n)
        r = self.correct(n, level="Major", immediate_action="Line stopped (test)", description="Corrected wording (test)")
        self.assertEqual(r.status_code, 200, r.content)
        cars = {c["car_number"]: c for c in self.vet_list().json()["cars"]}
        self.assertIn(n, cars)
        self.assertEqual((cars[n]["level"], cars[n]["description"]), ("Major", "Corrected wording (test)"))
        self.assertNotIn("Invented finding (test)", str(cars[n]))      # the old wording is history, never shown

    def test_a_major_corrected_to_minor_leaves_the_vets_list(self):
        n = self.raise_nc(level="Major", due_on=self.due)["car_number"]
        self.issue(n)
        self.assertIn(n, [c["car_number"] for c in self.vet_list().json()["cars"]])
        self.assertEqual(self.correct(n, level="Minor").status_code, 200)
        self.assertNotIn(n, [c["car_number"] for c in self.vet_list().json()["cars"]])


class Day3AlertsNameTheCorrectedLevelTests(InteractionCase):
    def test_the_overdue_alert_names_the_corrected_level_and_area(self):
        n = self.issued(self.days(-3))                                   # raised Major, Slaughter floor
        self.assertEqual(self.correct(n, level="Minor", area="Chiller").status_code, 200)
        run_day3_alerts()
        s = self.overdue(n).get().summary
        self.assertIn(": Minor, Chiller, to the ", s)
        self.assertNotIn("Major", s)
        self.assertNotIn("Slaughter floor", s)

    def test_the_not_issued_alert_names_the_corrected_level_and_area(self):
        import datetime
        from alerts.tests.test_a12_day3_alerts import at
        from ledger.tests.helpers import SA
        n = self.raise_nc(due_on=self.today().isoformat())["car_number"]
        self.assertEqual(self.correct(n, level="Minor", area="Chiller").status_code, 200)
        raised = self.nc(n).raised_at.astimezone(SA).date()
        run_day3_alerts(now=at(raised + datetime.timedelta(days=3)))
        s = self.not_issued(n).get().summary
        self.assertIn(": Minor, Chiller, to the ", s)
        self.assertNotIn("Slaughter floor", s)


class FollowUpLineShowsTheCorrectedWordingTests(FollowUpSpeedCase):
    def test_a_corrected_car_in_the_box_shows_and_hashes_the_corrected_wording(self):
        self.on_old_day()
        n = self.raise_nc(due_on=self.due, clause="Reg 1 (invented)")["car_number"]
        c = self.car(n)
        self.client.force_login(self.rm.user)
        r = self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/correct",
                             {"immediate_action": "Corrected action (test)", "clause": "Reg 2 (invented)", "reason": "Wrong regulation (test)"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.on_today()
        line = next(x for x in self.state()["follow_up"]["cars"] if x["car_number"] == n)
        self.assertEqual((line["immediate_action"], line["clause"]), ("Corrected action (test)", "Reg 2 (invented)"))
        self.assertEqual(line["car_hash"], car.car_hash(NonConformance.objects.get(car_number=n)))
        self.assertNotIn("recipient", line)                               # design 2.7: the type only
