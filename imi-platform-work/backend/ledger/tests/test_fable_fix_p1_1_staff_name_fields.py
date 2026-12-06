"""Fable review 17 Nov 2026, P1-1: an FSA staff member's name typed as "Corrected by" (reply) or "Received by" (receipt) on a CAR against
FSA staff must follow the same rule as the recipient's name (Louis, 16 Nov 2026, second sheet, answer 4): seen only by the regional
manager in scope and the IMI manager, never on a print "for outside FSA", never in the record state (the same for every phone).

Fields judged (report: batchA-part2-fable-fixes-agent-report-17nov.md): `corrected_by` and `received_by` are name fields (hidden);
root cause, corrective action, check note, review text and withdrawal reason are notes by nature (shown as typed). Invented data only."""
import json

from .helpers import now_sa
from .test_car_a4_receipt_and_reply import A4Case

NAME = "Jabulani Invented-Staffname"


class StaffNameFieldsCase(A4Case):
    def staff_car_with_names(self, rtype="fsa_staff"):
        n = self.raised_and_issued(rtype, person=self.insp2 if rtype == "fsa_staff" else None)
        c = self.car(n)
        r = self.send("nc.receipt", {"nc_id": c["nc_id"], "received_by": NAME, "received_on": now_sa().date().isoformat(),
                                     "signed_on_paper": True})[0]
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(self.reply(n, corrected_by=NAME)["outcome"], "accepted")
        return n

    def ca13(self, n, who, external=False):
        return {x["no"]: x["value"] for x in self.print_of(n, who, external).json()["lines"]}["CA13"]


class StaffNameFieldsTests(StaffNameFieldsCase):
    def test_the_external_print_never_carries_the_corrected_by_name(self):
        n = self.staff_car_with_names()
        for who in (self.rm, self.imi):
            with self.subTest(who=who.login_name):
                p = self.print_of(n, who, external=True).json()
                self.assertNotIn(NAME, json.dumps(p))
                self.assertIn("FSA staff", self.ca13(n, who, external=True))

    def test_only_the_rm_in_scope_and_the_imi_manager_see_it_on_the_inside_print(self):
        n = self.staff_car_with_names()
        for who in (self.rm, self.imi):
            with self.subTest(who=who.login_name):
                self.assertIn(NAME, self.ca13(n, who))
        for who in (self.arm, self.ho, self.insp1):
            with self.subTest(who=who.login_name):
                self.assertNotIn(NAME, json.dumps(self.print_of(n, who).json()))

    def test_the_record_state_never_carries_either_name(self):
        n = self.staff_car_with_names()
        c = self.car(n)
        self.assertNotIn(NAME, json.dumps(c))
        self.assertEqual(c["replies"][0]["corrected_by"], "FSA staff")
        self.assertEqual(c["receipts"][0]["received_by"], "FSA staff")
        self.assertNotIn(NAME, json.dumps(self.state()))

    def test_the_notes_are_still_shown_as_typed(self):
        n = self.staff_car_with_names()
        c = self.car(n)
        self.assertEqual(c["replies"][0]["root_cause"], "Invented root cause (test)")
        self.assertEqual(c["replies"][0]["corrective_action"], "Invented fix (test)")

    def test_a_car_to_the_abattoir_still_shows_both_names_to_everyone(self):
        n = self.staff_car_with_names(rtype="abattoir")
        c = self.car(n)
        self.assertEqual((c["replies"][0]["corrected_by"], c["receipts"][0]["received_by"]), (NAME, NAME))
        self.assertIn(NAME, self.ca13(n, self.rm, external=True))
        self.assertIn(NAME, self.ca13(n, self.arm))
