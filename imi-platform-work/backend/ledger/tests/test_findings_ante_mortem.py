"""Louis's answer 1 (13 Nov 2026): an ante-mortem problem (dead or dying animals in the pens, a welfare problem, no health
declaration, no potable water) is a FINDING. It is recorded and shown (the manager page, the Morning report), flagged. It is NOT
a failed item (no written reason is forced) and it does NOT block "MAY commence": the inspector decides.
Written before the change; the "shown" tests failed (no findings in the record's picture)."""
from ledger.models import Decision

from .test_decisions import MorningCase

ALL_FOUR = {"am.declaration": "no", "am.dead": "yes", "am.welfare": "yes", "am.water": "no"}


class AnteMortemFindingTests(MorningCase):
    def raise_findings(self, which=ALL_FOUR):
        for k, a in which.items():
            self.assertEqual(self.put(k, 1, {"answer": a})["outcome"], "accepted")

    def test_a_problem_answer_is_recorded_as_a_finding_and_is_not_a_failed_item(self):
        self.assertEqual(self.state()["findings"], [])                       # the base morning has no problem
        self.raise_findings({"am.dead": "yes"})
        st = self.state()
        self.assertEqual([f["item_key"] for f in st["findings"]], ["am.dead"])
        self.assertEqual(st["findings"][0]["text"], "Dead or dying in the pens: Yes")
        self.assertEqual(st["fails"], [])                                    # not a failed item
        self.assertTrue(st["complete"])                                      # and the Morning is still complete
        self.assertEqual(st["am_problems"], ["am.dead#1"])

    def test_all_four_kinds_are_findings_each_with_its_own_wording(self):
        self.raise_findings()
        texts = [f["text"] for f in self.state()["findings"]]
        self.assertEqual(texts, ["Health declaration present: No", "Dead or dying in the pens: Yes", "Welfare problem: Yes", "Potable water: No"])

    def test_the_inspector_may_record_MAY_with_no_reason_while_findings_stand(self):
        """The inspector, not the system, decides whether slaughter can start."""
        self.raise_findings()
        r = self.decide("may")                                                # no reasons typed
        self.assertEqual(r["outcome"], "accepted", r)
        d = Decision.objects.get()
        self.assertEqual((d.verdict, d.reasons, d.fails_count), ("may", "", 0))
        st = self.state()
        self.assertEqual((st["morning_state"], st["instruction_active"], len(st["findings"])), ("decided_may", False, 4))

    def test_the_inspector_may_also_record_NOT_with_findings(self):
        self.raise_findings({"am.water": "no"})
        self.assertEqual(self.decide("not", "No potable water; waiting (test)")["outcome"], "accepted")

    def test_the_morning_report_shows_the_findings(self):
        self.raise_findings()
        self.decide("may")
        body = self.report().json()
        self.assertEqual(len(body["findings"]), 4)
        self.assertEqual(body["findings"][1], {"item_key": "am.dead", "label": "Dead or dying in the pens", "answer": "yes",
                                                "text": "Dead or dying in the pens: Yes"})
        self.assertEqual(body["fails"], [])

    def test_the_manager_page_data_shows_the_findings_flagged(self):
        self.raise_findings({"am.dead": "yes", "am.water": "no"})
        self.decide("may")
        self.client.force_login(self.rm.user)
        row = self.client.get("/api/v1/manager/today").json()["records"][0]
        self.assertEqual(row["findings_count"], 2)
        self.assertEqual(row["findings"], ["Dead or dying in the pens: Yes", "Potable water: No"])
        self.assertEqual(row["morning_state"], "decided_may")

    def test_a_manager_out_of_scope_sees_no_findings(self):
        self.raise_findings({"am.dead": "yes"})
        self.client.force_login(self.rm_s.user)
        self.assertEqual(self.client.get("/api/v1/manager/today").json()["records"], [])

    def test_a_finding_that_is_corrected_away_is_no_longer_shown_and_the_decision_is_out_of_date(self):
        self.raise_findings({"am.dead": "yes"})
        self.decide("may")
        self.assertEqual(self.put("am.dead", 1, {"answer": "no"})["outcome"], "accepted")
        st = self.state()
        self.assertEqual(st["findings"], [])
        self.assertTrue(st["out_of_date"])                                    # R12: the facts changed after the decision
