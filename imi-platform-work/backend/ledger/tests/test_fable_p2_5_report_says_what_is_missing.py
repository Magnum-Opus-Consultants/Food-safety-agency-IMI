"""Fable review of fix-codex-r2, P2-5 (14 Nov 2026): since a stop is accepted on an incomplete Morning (Codex r2 D), the Morning report
route returned 200 for such a Morning with the decision, the values and the failures, but WITHOUT saying which answers are missing. A
reader takes a blank for "checked". The report now says whether the Morning is complete, lists what is missing (pre-operational and
ante-mortem) and carries a plain sentence. Written before the change; the tests failed."""
from .test_decisions import MorningCase


class ReportOfAnIncompleteMorningTests(MorningCase):
    def setUp(self):
        super().setUp()
        self.put("pre.ster", 2, {"clear": True})                 # a sterilizer reading is missing
        assert self.state()["missing"], "the Morning must be incomplete for these tests"
        r = self.decide("not", "Sterilizer 1 failed, the rest not checked yet (test)")
        assert r["outcome"] == "accepted", r

    def test_the_report_says_the_morning_is_not_complete_and_lists_what_is_missing(self):
        r = self.report()
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIs(body["complete"], False)
        self.assertEqual(body["missing"], self.state()["missing"])
        self.assertTrue(body["missing"], "the missing sterilizer reading is named")
        self.assertIn("am_missing", body)
        n = len(body["missing"]) + len(body["am_missing"])
        self.assertEqual(body["completeness_note"], f"The Morning is NOT complete: {n} answer(s) missing (listed). A blank is NOT a check.")


class ReportOfACompleteMorningTests(MorningCase):
    def test_a_complete_morning_says_so(self):
        self.assertEqual(self.decide("may")["outcome"], "accepted")
        body = self.report().json()
        self.assertIs(body["complete"], True)
        self.assertEqual(body["missing"], [])
        self.assertEqual(body["am_missing"], [])
        self.assertEqual(body["completeness_note"], "Every answer of the Morning is recorded.")
