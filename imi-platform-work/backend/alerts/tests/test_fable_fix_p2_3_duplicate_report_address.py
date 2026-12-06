"""Fable review 17 Nov 2026, P2-3: a slip in the Morning report mail list must never stop an inspector closing the Morning.

Before this fix the same address listed twice (active) made the database trigger insert two mails for one cause and address; the unique
rule refused it, and with it the Morning close, the second signature and the approval of a correction, at every abattoir. Now
(alerts/0060): the queue skips a second row for the same cause and address (ON CONFLICT DO NOTHING), and an address may be ACTIVE on
the list only once (case and spaces ignored). Existing duplicates are kept, never deleted: the oldest stays active, the others are
marked inactive. Invented data only."""
import importlib

from django.apps import apps as django_apps
from django.db import IntegrityError, transaction

from alerts.models import MorningReportMail, ReportRecipient
from ledger.tests.helpers import raw_sql
from ledger.tests.test_close_and_corrections import SIG
from ledger.tests.test_decisions import MorningCase
from ledger.tests.test_one_more_decision import OneMoreDecisionCase

ADDR = "morning-report@imi-dev.invalid"


def drop_the_address_rule():
    """Inside the test's own transaction only (rolled back afterwards): lets a duplicate in, as an older list or a hand edit would."""
    raw_sql("DROP INDEX IF EXISTS report_recipient_address_once")


class DuplicateAddressCase(OneMoreDecisionCase):
    def setUp(self):
        MorningCase.setUp(self)                       # the duplicate goes on the list BEFORE the close
        drop_the_address_rule()
        ReportRecipient.objects.create(label="CEO again (test)", address=ADDR)
        self.decide("may")
        self.close_result = self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]


class DuplicateAddressNeverRefusesTests(DuplicateAddressCase):
    def test_the_morning_close_is_accepted_with_one_mail_per_address(self):
        self.assertEqual(self.close_result["outcome"], "accepted", self.close_result)
        self.assertEqual(MorningReportMail.objects.filter(kind="closed", recipient_address=ADDR).count(), 1)

    def test_an_approved_correction_and_the_second_signature_are_accepted(self):
        self.correct()                                                    # asserts the approval answered 200
        self.decide("may")
        r = self.resign()
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(MorningReportMail.objects.filter(kind="updated", recipient_address=ADDR).count(), 2)   # one per cause


class AddressOnceTests(MorningCase):
    def test_an_address_is_active_on_the_list_only_once_case_and_spaces_ignored(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ReportRecipient.objects.create(label="again (test)", address=" Morning-Report@IMI-dev.invalid ")
        ReportRecipient.objects.create(label="inactive copy (test)", address=ADDR, active=False)    # an inactive copy is allowed
        self.assertEqual(ReportRecipient.objects.filter(active=True).count(), 1)

    def test_the_migration_keeps_the_oldest_active_and_marks_the_others_inactive_never_deleting(self):
        drop_the_address_rule()
        b = ReportRecipient.objects.create(label="B (test)", address=ADDR.upper())
        c = ReportRecipient.objects.create(label="C (test)", address="other@imi-dev.invalid")
        oldest = ReportRecipient.objects.order_by("pk").first()
        before = ReportRecipient.objects.count()
        importlib.import_module("alerts.migrations.0060_report_address_once").one_active_per_address(django_apps, None)
        self.assertEqual(ReportRecipient.objects.count(), before)                  # nothing deleted
        self.assertTrue(ReportRecipient.objects.get(pk=oldest.pk).active)
        self.assertFalse(ReportRecipient.objects.get(pk=b.pk).active)
        self.assertTrue(ReportRecipient.objects.get(pk=c.pk).active)
