"""Fix batch 6, item 2 (Codex round 3, P2-1, 19 Nov 2026): the CAR print's CA6 "Date CA must be corrected" and the register's due date
are the CURRENT operative date: the current round's due date (after a regional manager's extension, a 'not effective' check or a
'returned' review), and before the issue the inspector's latest change. The original date signed at issue stays visible on the print,
labelled "Original due date". No stored row is changed. Invented dates only."""
from ledger.models import NcIssue

from .test_car_a6_due_change_and_withdrawal import A6Case
from .test_car_a8_review_and_close import A8Case


class Fix6Case(A8Case, A6Case):
    def ca6(self, number, who=None, external=False):
        p = self.print_of(number, who or self.rm, external).json()
        return {x["no"]: x["value"] for x in p["lines"]}["CA6"], p

    def reg_due(self, number, who=None):
        return next(x for x in self.register(who or self.rm).json()["rows"] if x["N2"] == number)["due_on"]


class Fix6PrintDueTests(Fix6Case):
    def test_an_extension_by_the_regional_manager_shows_on_the_print_and_the_register(self):
        n = self.raise_nc(due_on=self.day(7))["car_number"]
        self.issue(n)
        self.assertEqual(self.ca6(n)[0], self.day(7))
        self.assertEqual(self.due_change(n, self.rm, self.day(17)).status_code, 200)       # 16 -> 26 Nov in Codex's example
        self.assertEqual(self.car(n)["round_due_on"], self.day(17))
        ca6, p = self.ca6(n)
        self.assertEqual(ca6, self.day(17))
        self.assertEqual(p["original_due_on"], self.day(7))
        self.assertIn(f"Original due date: {self.day(7)}", " ".join(p["marks"]))
        self.assertEqual(self.reg_due(n), self.day(17))
        ext_ca6, ext = self.ca6(n, external=True)                                         # the print for outside FSA carries the same date
        self.assertEqual(ext_ca6, self.day(17))
        self.assertEqual(NcIssue.objects.get(nc__car_number=n).due_on.isoformat(), self.day(7))   # the stored issue row is unchanged

    def test_a_returned_review_starting_round_2_shows_the_new_date(self):
        n = self.raise_nc(due_on=self.day(7))["car_number"]
        self.issue(n)
        self.assertEqual(self.due_change(n, self.rm, self.day(17)).status_code, 200)
        self.reply(n)
        self.check(n, True)
        r = self.review(n, self.rm, outcome="returned", text="Root cause not addressed (test)", new_due_on=self.day(25))
        self.assertEqual((r.status_code, r.json()["round_no"]), (200, 2))
        ca6, p = self.ca6(n)
        self.assertEqual(ca6, self.day(25))
        self.assertEqual(p["original_due_on"], self.day(7))
        self.assertEqual(self.reg_due(n), self.day(25))

    def test_a_not_effective_check_starting_round_2_shows_the_new_date(self):
        n = self.raise_nc(due_on=self.day(7))["car_number"]
        self.issue(n)
        self.reply(n)
        self.check(n, False, new_due_on=self.day(12))
        self.assertEqual(self.ca6(n)[0], self.day(12))
        self.assertEqual(self.reg_due(n), self.day(12))

    def test_before_the_issue_the_inspectors_due_date_change_shows(self):
        n = self.raise_nc(due_on=self.day(7))["car_number"]
        self.assertEqual(self.inspector_due(n, self.day(14))["outcome"], "accepted")
        ca6, p = self.ca6(n)
        self.assertEqual(ca6, self.day(14))
        self.assertNotIn("original_due_on", p)                         # nothing was signed yet: no "original" line
        self.assertEqual(self.reg_due(n), self.day(14))

    def test_an_unchanged_car_prints_as_before(self):
        n = self.raise_nc(due_on=self.day(7))["car_number"]
        self.issue(n)
        ca6, p = self.ca6(n)
        self.assertEqual(ca6, self.day(7))
        self.assertNotIn("original_due_on", p)
        self.assertFalse(any(m.startswith("Original due date") for m in p["marks"]))
        self.assertEqual(self.reg_due(n), self.day(7))
