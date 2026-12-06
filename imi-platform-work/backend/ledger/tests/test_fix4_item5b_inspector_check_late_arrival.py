"""Fix batch 4 (19 Nov 2026), item 5b (A14 agent report 17 Nov, finding 3): an inspector's check on site that arrives for an EARLIER round
(or with an unknown round, or after the close or withdrawal) is stored, flagged and does not count, but it did not raise "late arrival" on
the CAR for the regional manager: part 1's `date_check_flags` read the replies and receipts only. The vet's late checks already did. Now
the inspector's checks are read too (also from the bulk rows of the register and the Follow-up box). Invented data only."""
from .test_car_a8_review_and_close import A8Case


class InspectorCheckLateArrivalTests(A8Case):
    def test_an_inspectors_check_for_an_earlier_round_raises_late_arrival(self):
        n = self.ready_major()
        self.assertNotIn("late_arrival", self.car(n)["flags"])
        self.check(n, False, new_due_on=self.day(4))                       # round 2 starts
        r = self.check(n, True, round_no=1)                                # typed for round 1: stored, flagged, does not count
        self.assertEqual(r["outcome"], "accepted", r)
        line = [c for c in self.car(n)["checks"] if "typed_for_an_earlier_round" in c["flags"]]
        self.assertEqual(len(line), 1)
        self.assertFalse(line[0]["counts"])
        self.assertIn("late_arrival", self.car(n)["flags"])
        row = next(x for x in self.register(self.rm).json()["rows"] if x["N2"] == n)       # the register (bulk rows) agrees
        self.assertIn("late_arrival", row["flags"])

    def test_an_inspectors_check_with_an_unknown_round_raises_late_arrival(self):
        n = self.ready_major()
        self.check(n, True, round_no=9)
        self.assertIn("late_arrival", self.car(n)["flags"])
