"""Batch A part 1, item A13 (design addendum 11 v2.5, A13 and B2; Louis, 12 Nov 2026): the Morning report e-mail.

Its OWN recipient list (in development only the reserved test address), never the alert rules; the SAME two development locks as the
alert mail; one mail when the Morning is closed; one more, marked "updated", after a second signature or an approved correction, and
in no other case; withheld while the report is out of date; recipient TYPES only, never a name. Invented data only."""
from django.core import mail
from django.test import override_settings

from alerts.mailer import MailerRefused, run_once
from alerts.models import MorningReportMail, RecipientRule, ReportRecipient
from ledger.tests.test_one_more_decision import OneMoreDecisionCase
from ledger.tests.test_decisions import MorningCase
from ledger.tests.test_close_and_corrections import SIG


def report_mails():
    return [m for m in mail.outbox if m.subject.startswith("IMI Morning report")]


class A13CloseTests(MorningCase):
    def close(self):
        self.decide("may")
        r = self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]
        assert r["outcome"] == "accepted", r

    def test_the_development_list_holds_only_the_test_address(self):
        self.assertEqual([r.address for r in ReportRecipient.objects.all()], ["morning-report@imi-dev.invalid"])

    def test_one_mail_on_close_none_on_refresh(self):
        self.client.force_login(self.rm.user)
        self.assertEqual(next(r for r in self.client.get("/api/v1/manager/today").json()["records"] if r["record_id"] == self.rid)["report_mail"],
                         "report not sent: Morning not closed")
        run_once()
        self.assertEqual(report_mails(), [])                        # a Morning never closed sends nothing
        self.close()
        run_once()
        self.assertEqual([m.to for m in report_mails()], [["morning-report@imi-dev.invalid"]])
        self.state(); self.report(); run_once(); run_once()          # refreshes and later passes send nothing more
        self.assertEqual(len(report_mails()), 1)
        self.assertNotIn("(updated)", report_mails()[0].subject)
        self.client.force_login(self.rm.user)
        self.assertEqual(next(r for r in self.client.get("/api/v1/manager/today").json()["records"] if r["record_id"] == self.rid)["report_mail"],
                         "report sent")

    def test_the_star_alert_rule_never_receives_it(self):
        RecipientRule.objects.create(alert_type="*", label="everyone (test)", address="all-alerts@imi-dev.invalid")
        self.close()
        run_once()
        self.assertFalse(any("all-alerts@imi-dev.invalid" in m.to for m in report_mails()))
        self.assertEqual(MorningReportMail.objects.filter(recipient_address="all-alerts@imi-dev.invalid").count(), 0)

    def test_a_real_address_on_the_report_list_is_blocked_in_development(self):
        ReportRecipient.objects.create(label="someone (test)", address="someone@example.com")
        self.close()
        run_once()
        self.assertFalse(any("someone@example.com" in m.to for m in mail.outbox))
        self.assertEqual(MorningReportMail.objects.get(recipient_address="someone@example.com").state, "blocked_by_dev_guard")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend")
    def test_the_mailer_refuses_a_network_mail_program(self):
        self.close()
        with self.assertRaises(MailerRefused):
            run_once()

    def test_the_mail_holds_recipient_types_and_never_a_name(self):
        self.send("nc.raise", {"area": "Lairage", "category": "c", "level": "Major", "description": "Invented (test)",
                               "immediate_action": "Stopped (test)", "recipient_type": "fsa_staff", "recipient_person_id": str(self.insp2.pk),
                               "recipient": "Secret Name Inspector"})
        self.send("nc.raise", {"area": "Lairage", "category": "c", "level": "Minor", "description": "Invented 2 (test)",
                               "recipient_type": "supplier", "recipient": "Hidden Supplier Name"})
        self.close()
        run_once()
        body = report_mails()[0].body
        self.assertIn("to the FSA staff", body)
        self.assertIn("to the supplier", body)
        for name in ("Secret Name", "insp2", "Hidden Supplier"):
            self.assertNotIn(name, body)
            self.assertNotIn(name, report_mails()[0].subject)
        self.assertIn("FOLLOW UP TODAY (not part of the signed Morning)", body)


class A13UpdatedTests(OneMoreDecisionCase):
    def test_one_updated_mail_after_an_approved_correction_and_one_after_the_second_signature_none_while_out_of_date(self):
        run_once()
        self.assertEqual(len(report_mails()), 1)                    # the close (setUp)
        self.correct()                                               # approved: the report is now out of date
        run_once()
        self.assertEqual(len(report_mails()), 1)                     # withheld while out of date
        self.assertEqual(MorningReportMail.objects.filter(kind="updated").get().state, "withheld")
        self.decide("may")
        self.resign()
        MorningReportMail.objects.filter(state="withheld").update(next_attempt_at=MorningReportMail.objects.first().created_at)
        run_once()
        subjects = [m.subject for m in report_mails()]
        self.assertEqual(len(subjects), 3)
        self.assertEqual(sum(s.endswith("(updated)") for s in subjects), 2)    # one for the correction, one for the second signature
        run_once()
        self.assertEqual(len(report_mails()), 3)

    def test_a_rejected_correction_sends_nothing(self):
        run_once()
        self.correct(verb="reject")
        run_once()
        self.assertEqual(len(report_mails()), 1)
