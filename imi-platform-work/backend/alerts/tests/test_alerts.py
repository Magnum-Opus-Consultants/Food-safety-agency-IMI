"""Item 9: alerts (R16 and the may-NOT / Critical alerts). An alert is written by a database trigger IN THE SAME
TRANSACTION as its cause; the mail helper then sends it. NOTHING leaves the Mac: the test outbox is Django's in-memory
one, and the helper refuses any address that does not end in .invalid (development guard)."""
import datetime
import time
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.utils import timezone

from alerts.mailer import run_once
from alerts.models import Alert, AlertDelivery, AlertDeliveryAttempt, RecipientRule
from ledger.tests.helpers import raw_sql
from ledger.tests.test_decisions import MorningCase


class AlertMakerTests(MorningCase):
    def notif(self, status, disease=""):
        return self.put("am.notifiable", 1, {"status": status, "disease": disease})

    def test_suspected_raises_one_alert_with_the_disease_and_a_delivery(self):
        """R16: phone L169 L172."""
        self.assertEqual(self.notif("suspected", "Brucellosis")["outcome"], "accepted")
        a = Alert.objects.get()
        self.assertEqual((a.alert_type, a.disease, a.joined_to_id), ("notifiable_disease", "Brucellosis", None))
        self.assertIn("INV-A", a.summary)
        self.assertIn("Brucellosis", a.summary)
        self.assertEqual(AlertDelivery.objects.filter(alert=a).count(), RecipientRule.objects.filter(alert_type__in=["*", a.alert_type]).count())

    def test_a_repeat_of_the_same_status_joins_the_alert_and_does_not_repeat(self):
        """R16: phone L175 L599 L606. CHANGED ON PURPOSE on 13 Nov 2026 (Louis, answer 2): suspected -> confirmed is no longer
        silent (it sends a SECOND e-mail, see test_second_mail_on_confirmed.py); only a repeat of the SAME status joins."""
        self.notif("suspected", "Brucellosis")
        first = Alert.objects.get()
        self.notif("suspected", "brucellosis ")
        self.notif("suspected", "Brucellosis")
        self.assertEqual(Alert.objects.filter(joined_to__isnull=True).count(), 1)
        self.assertEqual(Alert.objects.filter(joined_to=first).count(), 2)
        self.assertEqual(AlertDelivery.objects.filter(alert__joined_to__isnull=False).count(), 0)

    def test_another_disease_is_its_own_alert(self):
        self.notif("suspected", "Brucellosis")
        self.notif("suspected", "Tuberculosis")
        self.assertEqual(Alert.objects.filter(joined_to__isnull=True).count(), 2)

    def test_the_answer_can_never_go_back_to_none(self):
        """R16: phone L173 L602 (cannot be set back to none, or cleared, by the program or by SQL)."""
        self.notif("suspected", "Brucellosis")
        self.assertEqual(self.notif("none")["reason_code"], "notifiable_cannot_be_cleared")
        self.assertEqual(self.put("am.notifiable", 1, {"clear": True})["reason_code"], "notifiable_cannot_be_cleared")
        with self.assertRaisesRegex(DatabaseError, "cannot go back"):
            raw_sql("INSERT INTO ledger_entry (entry_id, message_id, record_id, part, item_key, slot, value_json, author_id, entered_at, status)"
                    " VALUES (gen_random_uuid(), %s, %s, 'morning', 'am.notifiable', 1, '{\"status\": \"none\"}', %s, now(), 'applied')",
                    (self.receipt().pk, self.rid, self.insp1.pk))

    def test_none_makes_no_alert(self):
        self.assertEqual(Alert.objects.count(), 0)          # the base morning answered "none"

    def test_may_not_commence_and_a_critical_raise_alerts_a_minor_does_not(self):
        self.decide("not", "Failed (test)")
        self.nc("Minor", imm=None)
        self.nc("Major")
        self.nc("Critical")
        self.assertEqual(sorted(Alert.objects.values_list("alert_type", flat=True)), ["critical_nc", "may_not_commence"])

    def test_the_alert_is_made_in_the_same_transaction_as_its_cause(self):
        """A crash after the cause cannot lose the alert; a cause that is refused leaves no alert."""
        self.decide("not", "Failed (test)")
        self.assertEqual(Alert.objects.filter(alert_type="may_not_commence").count(), 1)
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_decision (decision_id, message_id, record_id, decision_seq, verdict, reasons, facts_hash, fails_count,"
                    " missing_count, decided_by_id, decided_at, received_at) VALUES (gen_random_uuid(), %s, %s, 0, 'not', '', 'x', 0, 0, %s, now(), now())",
                    (self.receipt().pk, self.rid, self.insp1.pk))
        self.assertEqual(Alert.objects.filter(alert_type="may_not_commence").count(), 1)

    def test_alerts_cannot_be_changed_or_removed(self):
        self.decide("not", "Failed (test)")
        with self.assertRaisesRegex(DatabaseError, "append-only"):
            raw_sql("UPDATE alerts_alert SET summary = 'x'")
        with self.assertRaisesRegex(DatabaseError, "append-only"):
            raw_sql("DELETE FROM alerts_alertdelivery")

    def test_the_mailer_may_change_only_the_delivery_columns(self):
        self.decide("not", "Failed (test)")
        with self.assertRaisesRegex(DatabaseError, "only the delivery state"):
            raw_sql("UPDATE alerts_alertdelivery SET recipient_address = 'someone@example.com'")
        raw_sql("UPDATE alerts_alertdelivery SET attempts = attempts + 1")

    def test_alert_text_has_no_personal_data(self):
        self.decide("not", "Inspector Test 1 says the sterilizer failed (test)")
        a = Alert.objects.get()
        self.assertNotIn("Inspector", a.summary)
        self.assertNotIn("insp1", a.summary)


class MailerTests(MorningCase):
    def test_20_alerts_reach_the_test_inbox_within_2_minutes(self):
        """Design test suite 8: 20 of 20 (our path only; real-world delivery waits on Data Keepers)."""
        for i in range(20):
            self.nc("Critical", desc=f"Finding {i} (test)")
        t0 = time.monotonic()
        run_once()
        took = time.monotonic() - t0
        self.assertEqual(len(mail.outbox), 20 * RecipientRule.objects.filter(alert_type__in=["*", "critical_nc"]).count())
        self.assertEqual(AlertDelivery.objects.filter(state="sent").count(), len(mail.outbox))
        self.assertLess(took, 120)
        for m in mail.outbox:
            self.assertTrue(all(a.endswith(".invalid") for a in m.to), m.to)

    def test_the_dev_guard_blocks_a_real_looking_address(self):
        RecipientRule.objects.create(alert_type="*", label="Real-looking (test)", address="someone@example.com")
        self.decide("not", "Failed (test)")
        run_once()
        blocked = AlertDelivery.objects.get(recipient_address="someone@example.com")
        self.assertEqual(blocked.state, "blocked_by_dev_guard")
        self.assertFalse(any("someone@example.com" in m.to for m in mail.outbox))
        self.assertEqual(len(mail.outbox), AlertDelivery.objects.filter(state="sent").count())

    def test_a_failed_send_is_retried_with_growing_waits_and_written_down(self):
        self.decide("not", "Failed (test)")
        with mock.patch("alerts.mailer.send_one", side_effect=OSError("catcher down (test)")):
            run_once()
        d = AlertDelivery.objects.get()
        self.assertEqual((d.state, d.attempts), ("failed", 1))
        self.assertGreater(d.next_attempt_at, timezone.now() + datetime.timedelta(seconds=50))
        self.assertIn("catcher down", d.last_error)
        run_once()                                       # not due yet: nothing happens
        self.assertEqual(AlertDelivery.objects.get().attempts, 1)
        AlertDelivery.objects.update(next_attempt_at=timezone.now())
        run_once()
        d = AlertDelivery.objects.get()
        self.assertEqual((d.state, d.attempts), ("sent", 2))
        self.assertEqual(list(AlertDeliveryAttempt.objects.filter(delivery=d).order_by("attempt_no").values_list("outcome", flat=True)),
                         ["failed", "sent"])

    def test_the_alert_survives_a_mailer_that_always_fails(self):
        self.nc("Critical")
        with mock.patch("alerts.mailer.send_one", side_effect=OSError("down")):
            run_once()
        self.assertEqual(Alert.objects.count(), 1)
        self.assertEqual(AlertDelivery.objects.get().state, "failed")

    def test_the_mail_text_carries_abattoir_type_time_and_a_link_and_no_names(self):
        self.decide("not", "Failed (test)")
        run_once()
        body = mail.outbox[0].body
        self.assertIn("INV-A", body)
        self.assertIn("may NOT commence", body)
        self.assertIn("/manager", body)
        self.assertNotIn("insp1", body)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend")
    def test_the_mailer_refuses_to_run_with_a_real_sender_in_development(self):
        with self.assertRaises(CommandError):
            call_command("run_mailer", "--once")

    def test_heartbeat_and_readyz(self):
        self.assertEqual(self.client.get("/api/readyz").status_code, 503)      # the helper has never run
        run_once()
        r = self.client.get("/api/readyz")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.json()), {"ready"})
