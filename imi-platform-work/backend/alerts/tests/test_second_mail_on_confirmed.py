"""Louis's answer 2 (13 Nov 2026): a suspected notifiable disease later CONFIRMED gets ONE e-mail when suspected and a SECOND
e-mail when it becomes confirmed; no e-mail for repeats of the same status. Made by the database in the same transaction as the
cause (like every alert). Development mail goes only to the file/in-memory catcher, addressed to alerts@imi-dev.invalid.
Written before the change; the "second e-mail" tests failed (the second status joined the first alert and sent nothing)."""
from django.core import mail
from django.db import transaction

from alerts.mailer import run_once
from alerts.models import Alert, AlertDelivery
from ledger.tests.helpers import raw_sql
from ledger.tests.test_decisions import MorningCase


class SecondMailOnConfirmedTests(MorningCase):
    def notif(self, status, disease="Brucellosis"):
        return self.put("am.notifiable", 1, {"status": status, "disease": disease})

    def roots(self, disease="Brucellosis"):
        return list(Alert.objects.filter(alert_type="notifiable_disease", joined_to__isnull=True, disease=disease).order_by("created_at"))

    def test_suspected_then_confirmed_makes_two_alerts_each_with_its_own_delivery(self):
        self.notif("suspected")
        self.notif("confirmed")
        first, second = self.roots()
        self.assertIn("SUSPECTED", first.summary)
        self.assertIn("CONFIRMED", second.summary)
        self.assertIn("Brucellosis", second.summary)
        self.assertIsNone(second.joined_to_id)
        per_alert = [AlertDelivery.objects.filter(alert=a).count() for a in (first, second)]
        self.assertEqual(per_alert[0], per_alert[1])
        self.assertGreaterEqual(per_alert[1], 1)

    def test_two_mails_reach_the_test_catcher_only_and_the_subjects_say_which(self):
        self.notif("suspected")
        self.notif("confirmed")
        self.assertEqual(run_once(), 2)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual({tuple(m.to) for m in mail.outbox}, {("alerts@imi-dev.invalid",)})
        self.assertIn("SUSPECTED", mail.outbox[0].subject)
        self.assertIn("CONFIRMED", mail.outbox[1].subject)

    def test_repeats_of_the_same_status_send_nothing_more(self):
        self.notif("suspected")
        self.notif("suspected", "brucellosis ")
        self.notif("confirmed")
        self.notif("confirmed", "BRUCELLOSIS")
        self.notif("confirmed")
        self.assertEqual(len(self.roots()), 2)
        self.assertEqual(Alert.objects.filter(alert_type="notifiable_disease", joined_to__isnull=False).count(), 3)
        self.assertEqual(AlertDelivery.objects.filter(alert__joined_to__isnull=False).count(), 0)
        self.assertEqual(run_once(), AlertDelivery.objects.filter(alert__alert_type="notifiable_disease").count())
        self.assertEqual(len(mail.outbox), 2)                 # exactly two e-mails for this disease on this record

    def test_confirmed_straight_away_is_one_mail_and_a_later_suspected_adds_none(self):
        self.notif("confirmed")
        self.notif("suspected")                                # a lower status after a confirmation: nothing new to say
        self.assertEqual(len(self.roots()), 1)
        self.assertEqual(Alert.objects.filter(joined_to__isnull=False).count(), 1)
        run_once()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("CONFIRMED", mail.outbox[0].subject)

    def test_another_disease_has_its_own_pair(self):
        self.notif("suspected", "Brucellosis")
        self.notif("suspected", "Tuberculosis")
        self.notif("confirmed", "Tuberculosis")
        self.assertEqual(len(self.roots("Brucellosis")), 1)
        self.assertEqual(len(self.roots("Tuberculosis")), 2)

    def test_the_second_alert_is_made_in_the_same_transaction_as_its_cause(self):
        self.notif("suspected")
        self.assertEqual(len(self.roots()), 1)
        try:
            with transaction.atomic():
                raw_sql("INSERT INTO ledger_entry (entry_id, message_id, record_id, part, item_key, slot, value_json, author_id, entered_at, status)"
                        " VALUES (gen_random_uuid(), %s, %s, 'morning', 'am.notifiable', 1, %s::jsonb, %s, now(), 'applied')",
                        (self.receipt().pk, self.rid, '{"status": "confirmed", "disease": "Brucellosis"}', self.insp1.pk))
                self.assertEqual(len(self.roots()), 2)         # made with its cause
                raise RuntimeError("roll back")
        except RuntimeError:
            pass
        self.assertEqual(len(self.roots()), 1)                  # the cause rolled back, so did the alert

    def test_a_held_confirmed_report_still_raises_its_alert_and_applying_it_later_joins_it(self):
        """F-S2 together with this change: a held answer raises the alert on arrival; applying it later adds no e-mail."""
        from ledger.tests.helpers import entry_msg, results, sync
        self.notif("suspected")
        seen = self.state()["last_chain_seq"]
        self.assertEqual(self.put("am.notifiable", 1, {"status": "suspected", "disease": "Brucellosis"})["outcome"], "accepted")
        r = results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "am.notifiable", 1,
                                                                 {"status": "confirmed", "disease": "Brucellosis"}, base=seen)]))[0]
        self.assertEqual(r["outcome"], "held", r)
        self.assertEqual(len(self.roots()), 2)                  # suspected, and the held confirmed
        self.client.force_login(self.rm.user)
        res = self.client.post(f"/api/v1/manager/conflicts/{r['case_id']}/settle", {"outcome": "apply_held"}, content_type="application/json")
        self.assertEqual(res.status_code, 200, res.content[:200])
        self.assertEqual(len(self.roots()), 2)                  # the applied line joined the confirmed alert: no third e-mail
        run_once()
        self.assertEqual(len(mail.outbox), 2)

    def test_the_manager_alerts_list_names_the_status_of_each_alert(self):
        self.notif("suspected")
        self.notif("confirmed")
        self.client.force_login(self.rm.user)
        alerts = self.client.get("/api/v1/manager/alerts").json()["alerts"]
        self.assertEqual(sorted(a["disease_status"] for a in alerts), ["confirmed", "suspected"])
