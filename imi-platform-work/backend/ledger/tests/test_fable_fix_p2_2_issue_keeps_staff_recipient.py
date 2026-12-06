"""Fable review 17 Nov 2026, P2-2: a CAR raised against FSA staff keeps that recipient type and person at issue.

Before this fix the issue could name another type ("abattoir"), and every FSA-staff protection fell away: the recipient's own reply and
check counted, the CAR was no longer "Internal", an assistant regional manager could close it. Now an issue that changes the type or
the person of an FSA-staff raise is REFUSED with a plain reason (`recipient_type_changed`), and an issue sent by the recipient himself
is refused (`own_car`). A refusal loses nothing: an issue needs a signal, so the inspector sees the reason at once and the CAR stays
"raised, not issued" in the lists and the Follow-up box; a CAR is never a stop. The database holds the same rules (ledger/0090).
Invented data only."""
from django.db import DatabaseError

from ledger.models import NcIssue

from .helpers import raw_sql
from .test_car_a3_issue_and_prints import SIG
from .test_car_a4_receipt_and_reply import A4Case


class IssueKeepsStaffRecipientTests(A4Case):
    def staff_raise(self, person=None):
        person = person or self.insp2
        return self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient="Line inspector (invented)",
                             recipient_person_id=str(person.pk))["car_number"]

    def test_another_type_at_issue_is_refused_and_the_car_stays_raised(self):
        n = self.staff_raise()
        for rtype in ("abattoir", "supplier", "service_provider"):
            with self.subTest(rtype=rtype):
                r = self.issue(n, recipient_type=rtype, recipient="Someone (invented)")
                self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "recipient_type_changed"), r)
        self.assertEqual(NcIssue.objects.count(), 0)
        self.assertEqual(self.car(n)["status"], "raised")
        r = self.issue(n, recipient_type="fsa_staff", recipient="Line inspector (invented)")
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(NcIssue.objects.get().recipient_person_id, self.insp2.pk)

    def test_another_person_at_issue_is_refused(self):
        n = self.staff_raise()
        r = self.issue(n, recipient_type="fsa_staff", recipient="x", recipient_person_id=str(self.insp1.pk))
        self.assertEqual(r["reason_code"], "recipient_type_changed", r)
        self.assertEqual(NcIssue.objects.count(), 0)

    def test_the_recipient_himself_cannot_issue_his_own_car(self):
        n = self.staff_raise(self.insp2)
        c = self.car(n)
        r = self.send("nc.issue", {"nc_id": c["nc_id"], "recipient_type": "fsa_staff", "recipient": "x", "signature_png": SIG,
                                   "car_hash": c["car_hash"]}, who=self.insp2, dev=self.dev2)[0]
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "own_car"), r)
        self.assertEqual(NcIssue.objects.count(), 0)
        self.assertEqual(self.issue(n, recipient_type="fsa_staff", recipient="x")["outcome"], "accepted")

    def test_a_car_to_the_abattoir_may_still_be_issued_to_another_type(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.assertEqual(self.issue(n, recipient_type="supplier", recipient="Invented supplier")["outcome"], "accepted")

    def _raw_issue(self, nc_id, by, rtype, person):
        raw_sql("INSERT INTO ledger_ncissue (issue_id, nc_id, record_id, message_id, issued_by_id, recipient_type, recipient,"
                " recipient_person_id, due_on, due_added_at_issue, paper_car_no, signature_png, shown_hash, content_hash, issued_at)"
                " VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, 'x', %s, %s, false, '', '\\x00', 'h', 'h', now())",
                (nc_id, self.rid, self.receipt().pk, by.pk, rtype, person.pk if person else None, self.due))

    def test_the_database_holds_both_rules_on_its_own(self):
        n = self.staff_raise(self.insp2)
        nc_id = self.car(n)["nc_id"]
        for by, rtype, person in ((self.insp1, "abattoir", None), (self.insp1, "fsa_staff", self.insp1), (self.insp2, "fsa_staff", None),
                                  (self.insp2, "fsa_staff", self.insp2)):
            with self.subTest(by=by.login_name, rtype=rtype, person=person and person.login_name), self.assertRaises(DatabaseError):
                self._raw_issue(nc_id, by, rtype, person)
        self.assertEqual(NcIssue.objects.count(), 0)
        self._raw_issue(nc_id, self.insp1, "fsa_staff", self.insp2)               # the right type and person, by another inspector
        self.assertEqual(NcIssue.objects.count(), 1)
