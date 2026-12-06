"""Louis, 13 Nov 2026 (D9 and the earlier rule): "Line will not be stopped with a critical - inspectors and vet's decision."
A Critical non-conformance is RECORDED and ALERTS, but it does not by itself lock Production or stop the line. The only thing that
stops the line is the inspector's or vet's decision "may NOT commence". Production capture stays open during a Critical hold
unless the latest decision is "may NOT commence". Written before the change; the alert-wording test failed (the e-mail said
"the line is held")."""
from alerts.models import Alert
from ledger.models import Decision, LineHold

from .helpers import prod_msg, results, sync
from .test_decisions import MorningCase


class CriticalDoesNotStopTheLineTests(MorningCase):
    def probe(self, key="prod.count"):
        # the Production payload since the Production build (spec 29 Nov 2026): {"item_key", "slot", "data"}, content checked
        return results(sync(self, self.insp1, self.dev1, [prod_msg(self, self.rid, key)]))[0]

    def test_a_critical_before_any_decision_leaves_production_open(self):
        h = self.nc("Critical")
        self.assertEqual(h["outcome"], "accepted")
        r = self.probe()
        self.assertEqual((r["outcome"], r["warnings"]), ("accepted", ["no_decision"]))          # R14: a warning, never a block
        st = self.state()
        self.assertEqual((st["instruction_active"], st["morning_state"]), (False, "in_progress"))
        self.assertEqual(Decision.objects.count(), 0)                       # a Critical makes no decision by itself

    def test_a_critical_after_may_leaves_production_open_and_the_decision_as_it_was(self):
        self.decide("may")
        self.nc("Critical")
        r = self.probe()
        self.assertEqual((r["outcome"], r["warnings"]), ("accepted", []))
        st = self.state()
        self.assertEqual((st["morning_state"], st["instruction_active"], len(st["open_holds"])), ("decided_may", False, 1))
        self.assertEqual(Decision.objects.count(), 1)

    def test_the_database_lets_production_in_during_a_critical_hold_too(self):
        from .helpers import raw_sql
        self.decide("may")
        self.nc("Critical")
        raw_sql("INSERT INTO ledger_entry (entry_id, message_id, record_id, part, item_key, slot, value_text, author_id, entered_at, status)"
                " VALUES (gen_random_uuid(), %s, %s, 'production', 'prod.count', 1, '9', %s, now(), 'applied')",
                (self.receipt().pk, self.rid, self.insp1.pk))

    def test_only_the_inspectors_stop_locks_production_and_it_still_does(self):
        self.nc("Critical")
        self.assertEqual(self.probe()["outcome"], "accepted")
        self.decide("not", "Inspector and vet stopped the line (test)")
        self.assertEqual(self.probe()["reason_code"], "instruction_active")

    def test_the_critical_is_recorded_and_alerts_and_the_alert_does_not_claim_a_stop(self):
        h = self.nc("Critical")
        self.assertEqual(LineHold.objects.filter(release__isnull=True).count(), 1)         # recorded, with its own number, open
        a = Alert.objects.get(alert_type="critical_nc")
        self.assertNotIn("line is held", a.summary)
        self.assertNotIn("stopped", a.summary.lower())
        self.assertIn("recorded", a.summary)
        self.assertIn("inspector and the vet decide", a.summary)
        self.assertTrue(h["car_number"])
