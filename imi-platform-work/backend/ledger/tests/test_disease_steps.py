"""Form v2, addendum 08 3.5 (C015 V1): who was told about a notifiable disease (R25) and the case numbers (R26).

Never needed for 'complete', never part of the Morning's facts (no 'out of date'), allowed after the close and under 'may NOT
commence', never a new alert. A typed time more than 5 minutes in the future is refused; one before the day was opened is flagged.
The State vet is NOT mailed by the system (mail outside FSA needs Louis's word)."""
import datetime
import uuid

from django.db import DatabaseError, transaction
from django.test import TestCase

from alerts.models import Alert
from ledger.models import DiseaseNotification, DiseaseReport

from .helpers import now_sa, raw_sql
from .test_decisions import MorningCase

import base64
SIG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()


class DiseaseCase(MorningCase):
    def raise_disease(self, status="suspected"):
        r = self.put("am.notifiable", 1, {"status": status, "disease": "Lumpy Skin Disease"})
        assert r["outcome"] == "accepted", r

    def notify(self, **p):
        return self.send("disease.notify", p)[0]

    def report_cases(self, **p):
        return self.send("disease.report", p)[0]


class DiseaseNotificationTests(DiseaseCase):
    def test_nothing_can_be_recorded_without_a_suspected_or_confirmed_disease(self):
        self.assertEqual(self.notify(step="state_vet", notified=True, notified_at=now_sa().isoformat(), how="phone")["reason_code"], "no_disease_reported")
        self.assertEqual(self.report_cases(batch_size=5, cases=1)["reason_code"], "no_disease_reported")

    def test_state_vet_pending_until_recorded_yes_and_no_new_alert(self):
        self.raise_disease()
        alerts = Alert.objects.count()
        st = self.state()
        self.assertTrue(st["disease_steps"]["state_vet_pending"])
        self.assertIsNotNone(st["disease_steps"]["alert_queued_at"])            # the automatic e-mail to the regional managers
        r = self.notify(step="rm_phoned", notified_at=now_sa().isoformat(timespec="minutes"))
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertTrue(self.state()["disease_steps"]["state_vet_pending"])
        r = self.notify(step="state_vet", notified=False)
        self.assertTrue(self.state()["disease_steps"]["state_vet_pending"])
        r = self.notify(step="state_vet", notified=True, notified_at=now_sa().isoformat(), how="phone")
        self.assertEqual(r["outcome"], "accepted", r)
        st = self.state()
        self.assertFalse(st["disease_steps"]["state_vet_pending"])
        self.assertEqual(st["disease_steps"]["state_vet"]["how"], "phone")
        self.assertEqual(Alert.objects.count(), alerts)                           # R25: the steps never make an alert
        self.client.force_login(self.rm.user)
        row = next(x for x in self.client.get("/api/v1/manager/today").json()["records"] if x["record_id"] == self.rid)
        self.assertFalse(row["state_vet_pending"])

    def test_a_time_in_the_future_is_refused_by_the_program_and_the_database(self):
        self.raise_disease()
        later = (now_sa() + datetime.timedelta(minutes=20)).isoformat()
        self.assertEqual(self.notify(step="rm_phoned", notified_at=later)["reason_code"], "notified_time_in_future")
        with self.assertRaises(DatabaseError), transaction.atomic():
            rc = self.receipt()
            DiseaseNotification.objects.create(message=rc, record_id=self.rid, step="rm_phoned", notified=True,
                                               notified_at=now_sa() + datetime.timedelta(hours=1), recorded_by=self.insp1)

    def test_a_time_before_the_day_was_opened_is_flagged_not_refused(self):
        self.raise_disease()
        early = (now_sa() - datetime.timedelta(days=1)).isoformat()
        r = self.notify(step="state_vet", notified=True, notified_at=early, how="email")
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertTrue(self.state()["disease_steps"]["state_vet"]["before_day_opened"])

    def test_bad_shapes_are_refused(self):
        self.raise_disease()
        self.assertEqual(self.notify(step="mayor", notified=True)["reason_code"], "malformed")
        self.assertEqual(self.notify(step="state_vet", notified=True, how="phone")["reason_code"], "notified_time_required")
        self.assertEqual(self.notify(step="state_vet", notified=True, notified_at=now_sa().isoformat(), how="pigeon")["reason_code"], "bad_answer")

    def test_allowed_under_a_stop_and_after_the_close_and_never_out_of_date(self):
        self.raise_disease()
        self.decide("not", "Disease suspected (test)")
        r = self.notify(step="state_vet", notified=True, notified_at=now_sa().isoformat(), how="phone")
        self.assertEqual(r["outcome"], "accepted", r)                            # under "may NOT commence" (R13: not Production)
        self.resolve("Vet attended (test)")
        self.assertEqual(self.decide("may", "Vet says go (test)")["outcome"], "accepted")
        st = self.state()
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": st["facts_hash"]})[0]["outcome"], "accepted")
        r = self.report_cases(species="Bovine", lot="Lot 1", batch_size=12, cases=2, deaths=0, destroyed=0, slaughtered=2,
                              clinical_signs="Nodules (test)", action_taken="Isolated (test)")
        self.assertEqual(r["outcome"], "accepted", r)                            # after the close (R26)
        st2 = self.state()
        self.assertEqual((st2["out_of_date"], st2["facts_hash"]), (False, st["facts_hash"]))   # not part of the facts (R12)
        self.assertEqual(st2["disease_reports"][0]["cases"], 2)


class DiseaseReportTests(DiseaseCase):
    def test_cases_more_than_the_batch_are_refused_by_the_program_and_the_database(self):
        self.raise_disease("confirmed")
        self.assertEqual(self.report_cases(batch_size=5, cases=6)["reason_code"], "cases_exceed_batch")
        with self.assertRaises(DatabaseError), transaction.atomic():
            DiseaseReport.objects.create(message=self.receipt(), record_id=self.rid, batch_size=5, cases=6, recorded_by=self.insp1)

    def test_whole_numbers_only_and_the_other_sums_are_notes(self):
        self.raise_disease("confirmed")
        self.assertEqual(self.report_cases(batch_size="5", cases=1)["reason_code"], "bad_number")
        self.assertEqual(self.report_cases(batch_size=5, cases=-1)["reason_code"], "bad_number")
        r = self.report_cases(batch_size=5, cases=3, deaths=1, destroyed=0, slaughtered=0)
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(self.state()["disease_reports"][0]["note"], "Check: deaths 1 + destroyed 0 + slaughtered 0 = 1, cases 3.")

    def test_the_rows_are_append_only_and_chained(self):
        self.raise_disease()
        self.notify(step="rm_phoned", notified_at=now_sa().isoformat())
        self.report_cases(batch_size=5, cases=1)
        with self.assertRaises(DatabaseError):
            raw_sql("UPDATE ledger_diseasereport SET cases = 0")
        with self.assertRaises(DatabaseError):
            raw_sql("DELETE FROM ledger_diseasenotification")
        types = [r[0] for r in raw_sql("SELECT event_type FROM ledger_ledgerevent WHERE record_id = %s ORDER BY chain_seq", [self.rid])]
        self.assertIn("disease_notification", types)
        self.assertIn("disease_report", types)
        self.assertEqual(raw_sql("SELECT count(*) FROM imi_verify_chain(%s)", [self.rid])[0][0], 0)

    def test_another_abattoirs_inspector_is_refused(self):
        self.raise_disease()
        r, _ = self.send("disease.notify", {"step": "rm_phoned", "notified_at": now_sa().isoformat()}, who=self.insp3, dev=self.dev3)
        self.assertEqual(r["reason_code"], "wrong_abattoir")
