"""Fable review part 2 (18 Nov 2026), P2-1: the vet's page offered "Check on site" at every status, and the server took a vet's check of a
round that had no reply. A "not effective" then started round 2 with a new due date and wiped "overdue" (in effect a vet changed the due
date, which only the assistant regional manager and the regional manager may do, design 2.6); an "effective" before any reply sent the CAR
straight to "awaiting review" when the reply came, with no check of the actual fix.

The rule now: the vet's check counts only when the round it is typed for has a counting reply (the inspector's phone offers its check
only at "awaiting check"; the vet may also check at "awaiting review", Louis's ruling that the vet's check counts over the inspector's in
the same round, A14). A vet check of a round without a reply is stored, flagged and never counts (part 1's treatment of a check before
the issue, Fable P3-3); the database refuses a counting one on its own (IMIF5). The vet's list says per CAR whether the check may be
made (`may_check`), and the page shows the button only then. Invented people and dates only."""
from django.db import DatabaseError

from ledger.models import NcVetCheck

from .helpers import raw_sql
from .test_car_a1_raise_details import chain_problems
from .test_car_a14_vet_check import A14Case


class VetCheckNeedsAReplyTests(A14Case):
    def issued_overdue(self):
        n = self.raise_nc(due_on=self.day(-5))["car_number"]
        self.assertEqual(self.issue(n)["outcome"], "accepted")
        c = self.car(n)
        self.assertEqual((c["status"], c["round_no"]), ("issued", 1))
        self.assertIn("overdue", c["flags"])
        return n

    def test_not_effective_on_a_car_without_a_reply_is_stored_flagged_and_starts_no_round(self):
        n = self.issued_overdue()
        r = self.vet_check(n, False, new_due_on=self.day(10))
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(r.json()["counts"])
        self.assertIn("check_before_reply", r.json()["flags"])
        self.assertIn("no reply in this round yet: the check on site does not count", r.json()["flag_texts"])
        c = self.car(n)
        self.assertEqual((c["status"], c["round_no"], c["round_due_on"]), ("issued", 1, self.day(-5)))
        self.assertIn("overdue", c["flags"])                                          # overdue is NOT wiped
        self.assertEqual(NcVetCheck.objects.count(), 1)                               # stored, never lost
        self.assertEqual(chain_problems(self.rid), [])

    def test_effective_before_the_reply_does_not_let_the_reply_skip_the_check(self):
        n = self.issued_overdue()
        r = self.vet_check(n, True)
        self.assertFalse(r.json()["counts"])
        self.assertIn("check_before_reply", r.json()["flags"])
        self.reply(n)
        self.assertEqual(self.car(n)["status"], "awaiting_check")                    # the fix itself still needs its check
        self.assertEqual(self.review(n, self.rm).status_code, 409)

    def test_a_vet_check_at_awaiting_check_still_counts(self):
        n = self.ready()
        r = self.vet_check(n, True)
        self.assertTrue(r.json()["counts"], r.content)
        self.assertNotIn("check_before_reply", r.json()["flags"])
        self.assertEqual(self.car(n)["status"], "awaiting_review")

    def test_a_new_round_without_its_reply_is_the_same_case(self):
        n = self.ready()
        self.assertTrue(self.vet_check(n, False, new_due_on=self.day(3)).json()["counts"])    # round 2 starts, no round-2 reply yet
        r = self.vet_check(n, True, round_no=2)
        self.assertFalse(r.json()["counts"])
        self.assertIn("check_before_reply", r.json()["flags"])
        self.assertEqual(self.car(n)["status"], "issued")

    def test_the_database_refuses_a_counting_vet_check_without_a_reply(self):
        n = self.issued_overdue()
        c = self.car(n)
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_ncvetcheck (check_id, nc_id, record_id, message_id, vet_id, effective, note, new_due_on, round_no,"
                    " counts, flags, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, true, '', NULL, 1, true, '[]', now())",
                    (c["nc_id"], self.rid, self.receipt().pk, self.vet_a.pk))
        self.assertEqual(NcVetCheck.objects.count(), 0)

    def test_the_vets_list_says_when_the_check_may_be_made(self):
        n = self.issued_overdue()
        # a Major raised and issued but not replied is on the list (to follow up) but may not be checked yet
        cars = {c["car_number"]: c for c in self.vet_list().json()["cars"]}
        self.assertFalse(cars[n]["may_check"])
        self.reply(n)
        cars = {c["car_number"]: c for c in self.vet_list().json()["cars"]}
        self.assertTrue(cars[n]["may_check"])
        self.assertTrue(self.vet_check(n, True).json()["counts"])
        cars = {c["car_number"]: c for c in self.vet_list().json()["cars"]}
        self.assertEqual(cars[n]["status"], "awaiting_review")
        self.assertTrue(cars[n]["may_check"])                                         # Louis (A14): the vet's check counts over the inspector's
