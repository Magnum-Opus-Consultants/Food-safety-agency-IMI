"""Review finding F-S2 (13 Nov 2026): a notifiable disease report stored as HELD raised no alert. Written before the fix; failed."""

from alerts.models import Alert, AlertDelivery
from ledger.models import DailyRecord
from ledger.state import current_values

from .helpers import entry_msg, results, sync
from .test_decisions import MorningCase


class HeldDiseaseAlertTests(MorningCase):
    """F-S2 (R16). Two inspectors: the first answers 'none'; the second, whose phone had not seen that, reports
    'suspected'. First change wins, so the report is HELD for the regional manager. It must still raise the alert:
    a suspected notifiable disease may not wait, unseen, for somebody to settle a conflict."""

    def held_suspected(self):
        seen = self.state()["last_chain_seq"]
        self.assertEqual(self.put("am.notifiable", 1, {"status": "none", "disease": ""})["outcome"], "accepted")
        r = results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "am.notifiable", 1,
                                                                 {"status": "suspected", "disease": "Brucellosis"}, base=seen)]))[0]
        self.assertEqual(r["outcome"], "held", r)
        return r

    def test_a_held_suspected_disease_still_raises_the_alert(self):
        self.held_suspected()
        a = Alert.objects.get(alert_type="notifiable_disease")
        self.assertEqual((a.disease, a.joined_to_id), ("Brucellosis", None))
        self.assertGreaterEqual(AlertDelivery.objects.filter(alert=a, state="queued").count(), 1)

    def test_applying_the_held_report_joins_that_alert_and_does_not_repeat(self):
        r = self.held_suspected()
        self.client.force_login(self.rm.user)
        res = self.client.post(f"/api/v1/manager/conflicts/{r['case_id']}/settle", {"outcome": "apply_held"}, content_type="application/json")
        self.assertEqual(res.status_code, 200, res.content[:200])
        self.assertEqual(current_values(DailyRecord.objects.get(pk=self.rid))["am.notifiable#1"]["status"], "suspected")
        self.assertEqual(Alert.objects.filter(alert_type="notifiable_disease", joined_to__isnull=True).count(), 1)
        self.assertEqual(Alert.objects.filter(alert_type="notifiable_disease", joined_to__isnull=False).count(), 1)
        self.assertEqual(AlertDelivery.objects.filter(alert__alert_type="notifiable_disease").count(),
                         AlertDelivery.objects.filter(alert__joined_to__isnull=True, alert__alert_type="notifiable_disease").count())
