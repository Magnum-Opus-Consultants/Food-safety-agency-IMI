"""Batch A part 2, item A11 (design addendum 11 v2.6, 2.6 "Recipient by province", 4.1 row A11; P2-6; Louis's B5: the deviation alert
goes to the regional manager of the province). A recipient rule may name a PROVINCE: the regional manager of province X then receives the
alerts of abattoirs in province X only. An EMPTY province = all provinces (as every rule was before). The Morning report e-mail (A13)
keeps its OWN list and is never touched by these rules (the "*" rule never applies to it). Development: only .invalid test addresses;
the mail helper's two locks are unchanged. Invented data only."""
from django.core import mail

from alerts.mailer import run_once
from alerts.models import Alert, AlertDelivery, MorningReportMail, RecipientRule
from ledger.tests.helpers import full_morning_msgs, now_sa, open_msg, record_id_for, results, sync
from ledger.tests.test_car_a1_raise_details import A1Case
from ledger.tests.test_close_and_corrections import SIG
from ledger.tests.test_reading_deviation import DeviationCase

DEV_INBOX = "alerts@imi-dev.invalid"          # the seeded development rule: alert type "*", no province (= all)
PN = "rm-pn@imi-dev.invalid"
PS = "rm-ps@imi-dev.invalid"


def addresses(alert):
    return sorted(AlertDelivery.objects.filter(alert=alert).values_list("recipient_address", flat=True))


class A11Case(A1Case):
    def setUp(self):
        super().setUp()
        RecipientRule.objects.create(alert_type="*", province="PN", label="Regional manager PN (test)", address=PN)
        RecipientRule.objects.create(alert_type="*", province="PS", label="Regional manager PS (test)", address=PS)
        self.rid_a = self.rid
        self.rid_c = record_id_for(self.ab_c, now_sa().date())
        results(sync(self, self.insp3, self.dev3, [open_msg(self, abattoir=self.ab_c)]))
        assert all(r["outcome"] == "accepted" for r in results(sync(self, self.insp3, self.dev3, full_morning_msgs(self, self.rid_c))))

    def critical(self, at_c=False):
        before = set(Alert.objects.values_list("alert_id", flat=True))
        if at_c:
            self.rid = self.rid_c
            r = self.raise_nc(level="Critical", who=self.insp3, dev=self.dev3)
            self.rid = self.rid_a
        else:
            r = self.raise_nc(level="Critical")
        assert r["outcome"] == "accepted", r
        return Alert.objects.exclude(alert_id__in=before).get(alert_type="critical_nc")


class A11ProvinceTests(A11Case):
    def test_the_regional_manager_of_province_x_gets_x_alerts_only(self):
        a = self.critical()                                     # INV-A is in province PN
        self.assertEqual(addresses(a), sorted([DEV_INBOX, PN]))
        c = self.critical(at_c=True)                            # INV-C is in province PS
        self.assertEqual(c.abattoir_id, self.ab_c.abattoir_id)
        self.assertEqual(addresses(c), sorted([DEV_INBOX, PS]))

    def test_an_empty_province_means_all_provinces(self):
        RecipientRule.objects.create(alert_type="critical_nc", province="", label="Head office (test)", address="ho@imi-dev.invalid")
        a, c = self.critical(), self.critical(at_c=True)
        for x in (a, c):
            self.assertIn(DEV_INBOX, addresses(x))
            self.assertIn("ho@imi-dev.invalid", addresses(x))

    def test_the_province_is_matched_without_regard_to_capitals_or_spaces(self):
        RecipientRule.objects.create(alert_type="*", province=" pn ", label="Regional manager PN, typed loosely (test)",
                                     address="rm-pn-2@imi-dev.invalid")
        self.assertIn("rm-pn-2@imi-dev.invalid", addresses(self.critical()))
        self.assertNotIn("rm-pn-2@imi-dev.invalid", addresses(self.critical(at_c=True)))

    def test_the_alert_type_and_the_province_both_apply(self):
        RecipientRule.objects.create(alert_type="may_not_commence", province="PN", label="Stops only, PN (test)", address="stops-pn@imi-dev.invalid")
        self.assertNotIn("stops-pn@imi-dev.invalid", addresses(self.critical()))

    def test_the_mail_helper_sends_each_province_its_own_alert_and_keeps_the_development_lock(self):
        RecipientRule.objects.create(alert_type="*", province="PN", label="Real address (test)", address="someone@example.com")
        self.critical()
        run_once()
        sent = sorted(t for m in mail.outbox if m.subject.startswith("IMI alert") for t in m.to)
        self.assertEqual(sent, sorted([DEV_INBOX, PN]))                       # PS gets nothing for an abattoir in PN
        self.assertEqual(AlertDelivery.objects.get(recipient_address="someone@example.com").state, "blocked_by_dev_guard")

    def test_the_morning_report_mail_keeps_its_own_list(self):
        RecipientRule.objects.create(alert_type="*", province="", label="Everyone (test)", address="all-alerts@imi-dev.invalid")
        self.decide("may")
        r = self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(list(MorningReportMail.objects.values_list("recipient_address", flat=True)), ["morning-report@imi-dev.invalid"])
        run_once()
        to = [t for m in mail.outbox if m.subject.startswith("IMI Morning report") for t in m.to]
        self.assertEqual(to, ["morning-report@imi-dev.invalid"])
        for a in (PN, PS, DEV_INBOX, "all-alerts@imi-dev.invalid"):
            self.assertNotIn(a, to)

    def test_existing_rules_without_a_province_keep_receiving_everything(self):
        self.assertEqual(RecipientRule.objects.get(address=DEV_INBOX).province, "")


class A11DeviationByProvinceTests(DeviationCase):
    """Louis's B5: the deviation alert goes to the regional manager of the abattoir's province."""

    def test_the_deviation_alert_goes_to_the_regional_manager_of_the_province(self):
        RecipientRule.objects.create(alert_type="reading_deviation", province="PN", label="Regional manager PN (test)", address=PN)
        RecipientRule.objects.create(alert_type="reading_deviation", province="PS", label="Regional manager PS (test)", address=PS)
        self.fill_v2({"pre.ster#5": {"number": "5", "value": ""}})
        self.assertEqual(self.stop()["outcome"], "accepted")
        a = Alert.objects.get(alert_type="reading_deviation")
        self.assertEqual(addresses(a), sorted([DEV_INBOX, PN]))
