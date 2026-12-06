"""A15 walk 5 fix (17 Nov 2026): an FSA-staff CAR issued from the PHONE keeps the person named at the raise.

The phone's state shows an FSA-staff recipient as the type only (privacy, 2.3.1), so the phone's issue never sends
`recipient_person_id`. Before this fix the issue row then held NO person: the recipient got no in-app line, his OWN reply and check
COUNTED (R5-D1 broken) and the regional manager no longer saw the name. The database already fell back to the raise's person
(`imi_car_recipient_person`, ledger/0037); the program now does the same. Invented data only."""
from ledger.models import NcIssue, Notification

from .test_car_a4_receipt_and_reply import A4Case


class StaffPersonKeptAtIssue(A4Case):
    def raised_and_issued_like_the_phone(self, person, issue_type="fsa_staff"):
        n = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient="Line inspector (invented)",
                          recipient_person_id=str(person.pk))["car_number"]
        r = self.issue(n, recipient_type=issue_type, recipient="Line inspector (invented)")      # no recipient_person_id: as the phone sends it
        self.assertEqual(r["outcome"], "accepted", r)
        return n

    def test_the_issue_keeps_the_person_named_at_the_raise(self):
        n = self.raised_and_issued_like_the_phone(self.insp2)
        i = NcIssue.objects.get(nc__car_number=n)
        self.assertEqual(i.recipient_person_id, self.insp2.pk)

    def test_the_recipient_gets_the_in_app_line(self):
        n = self.raised_and_issued_like_the_phone(self.insp2)
        self.assertTrue(Notification.objects.filter(person=self.insp2, text__contains=n).exists())

    def test_the_recipients_own_reply_does_not_count(self):
        n = self.raised_and_issued_like_the_phone(self.insp2)
        r = self.reply(n, who=self.insp2, dev=self.dev2)
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertFalse(r["counts"])
        self.assertIn("typed_by_recipient", r["flags"])
        self.assertEqual(self.car(n)["status"], "issued")

    def test_a_different_type_at_issue_is_refused_the_person_is_never_lost(self):
        """CHANGED ON PURPOSE (Fable review 17 Nov 2026, P2-2): this used to confirm that an issue of another type dropped the person.
        An FSA-staff raise now keeps its type and person at issue; another type is refused (ledger/0090)."""
        n = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient="Line inspector (invented)",
                          recipient_person_id=str(self.insp2.pk))["car_number"]
        r = self.issue(n, recipient_type="supplier", recipient="Line inspector (invented)")
        self.assertEqual(r["reason_code"], "recipient_type_changed", r)
        self.assertFalse(NcIssue.objects.filter(nc__car_number=n).exists())
