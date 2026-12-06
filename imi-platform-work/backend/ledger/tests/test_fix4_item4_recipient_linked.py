"""Fix batch 4 (19 Nov 2026), item 4: the issue screen no longer asks for the name of an FSA staff member PICKED at the raise.

Practice copy report 18 Nov, question 2, and Fable part 2 appendix (`screens.js:709`): at issue the phone asked the inspector to type a
recipient name although the person was picked from the list at the raise; it invited him to type the name again. The server already keeps
the raise's person and fills "FSA staff member" when no name is sent (Fable P2-2 fix). The phone could not know the CAR was linked, because
the record state (the same for every phone) carries the recipient TYPE only. It now also carries `recipient_linked` (yes/no): it says THAT
a person is linked, never WHO (Louis, 16 Nov 2026, answer 4: the name only for the regional manager in scope and the IMI manager).
The same flag is on the Follow-up box line (a CAR of an earlier day is issued from there). Invented people only."""
import json
import uuid

from ledger.models import NcIssue

from .test_followup_box_speed import FollowUpSpeedCase


class RecipientLinkedTests(FollowUpSpeedCase):
    def test_the_record_state_says_that_the_car_is_linked_never_who(self):
        picked = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))["car_number"]
        typed = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient="the vet")["car_number"]
        unknown = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(uuid.uuid4()))["car_number"]
        abattoir = self.raise_nc(due_on=self.due)["car_number"]
        self.assertTrue(self.car(picked)["recipient_linked"])
        for n in (typed, unknown, abattoir):
            with self.subTest(car=n):
                self.assertFalse(self.car(n)["recipient_linked"])
        self.assertNotIn(self.insp2.display_name, json.dumps(self.state()["cars"]))

    def test_issued_without_typing_a_name_the_person_is_kept(self):
        n = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))["car_number"]
        self.assertEqual(self.issue(n, recipient_type="fsa_staff")["outcome"], "accepted")       # no name sent, as the phone now does
        i = NcIssue.objects.get(nc_id=self.car(n)["nc_id"])
        self.assertEqual((i.recipient_person_id, i.recipient), (self.insp2.pk, "FSA staff member"))
        self.assertTrue(self.car(n)["recipient_linked"])

    def test_the_follow_up_box_line_carries_the_same_flag(self):
        self.on_old_day()
        picked = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))["car_number"]
        typed = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient="the vet")["car_number"]
        self.on_today()
        box = {c["car_number"]: c for c in self.state()["follow_up"]["cars"]}
        self.assertTrue(box[picked]["recipient_linked"])
        self.assertFalse(box[typed]["recipient_linked"])
        self.assertNotIn(self.insp2.display_name, json.dumps(box))
