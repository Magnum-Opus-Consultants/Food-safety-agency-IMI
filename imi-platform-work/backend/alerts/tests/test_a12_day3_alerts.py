"""Batch A part 2, item A12 (design addendum 11 v2.6, 2.3, 2.4, 4.1 row A12; D6, N4, P2-5): the small timed job that writes the day-3
alerts for the regional manager of the abattoir's province (inside FSA only).

- OVERDUE: on or after the 3rd overdue SOUTH AFRICAN calendar day of the CURRENT round (overdue from the day after the due date: due
  10 June -> overdue 11, 12, 13 -> alert on 13 June), if not yet alerted in this round. A missed night is caught up; a new round (a check
  'not effective' or a review 'returned') alerts once more; never twice in one round (database unique).
- NOT ISSUED (N4): on or after the 3rd calendar day after the raise with no issue, once per CAR.
- A withdrawn or closed CAR never alerts. The alert TELLS; it changes nothing (D6, R-N7). Development: only .invalid addresses get mail.
The job is a command run by hand here; NOTHING schedules it (Louis allows scheduled jobs only on his own word). Invented dates only."""
import datetime
import io

from django.core import mail
from django.core.management import call_command
from django.db import DatabaseError

from alerts.day3 import run_day3_alerts
from alerts.mailer import run_once
from alerts.models import Alert, AlertDelivery, NcNotIssuedAlert, NcOverdueAlert, RecipientRule
from ledger.models import LedgerEvent, NonConformance
from ledger.tests.helpers import SA, now_sa, raw_sql
from ledger.tests.test_car_a1_raise_details import chain_problems
from ledger.tests.test_car_a8_review_and_close import A8Case
from ledger.tests.test_close_and_corrections import SIG

DEV_INBOX = "alerts@imi-dev.invalid"


def at(d, hh=1, mm=0):
    return datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=SA)


def utc(y, m, d, hh, mm):
    return datetime.datetime(y, m, d, hh, mm, tzinfo=datetime.timezone.utc)


class A12Case(A8Case):
    def today(self):
        return now_sa().date()

    def days(self, n):
        return self.today() + datetime.timedelta(days=n)

    def issued(self, due, **raise_extra):
        n = self.raise_nc(due_on=due.isoformat() if isinstance(due, datetime.date) else due, **raise_extra)["car_number"]
        r = self.issue(n, **({"recipient_type": raise_extra["recipient_type"], "recipient": "inspector",
                               "recipient_person_id": raise_extra.get("recipient_person_id")} if raise_extra.get("recipient_type") else {}))
        assert r["outcome"] == "accepted", r
        return n

    def nc(self, number):
        return NonConformance.objects.get(car_number=number)

    def overdue(self, number=None):
        qs = Alert.objects.filter(alert_type="car_overdue_day3")
        return qs.filter(cause_id__in=NcOverdueAlert.objects.filter(nc=self.nc(number)).values("row_id")) if number else qs

    def not_issued(self, number=None):
        qs = Alert.objects.filter(alert_type="car_not_issued_day3")
        return qs.filter(cause_id__in=NcNotIssuedAlert.objects.filter(nc=self.nc(number)).values("row_id")) if number else qs


class A12OverdueTests(A12Case):
    def test_the_3rd_overdue_day_alerts_once_and_the_2nd_does_not(self):
        n = self.issued(self.days(-2))                                      # overdue yesterday and today: 2 days
        self.assertEqual(run_day3_alerts()["overdue"], 0)
        self.assertEqual(self.overdue(n).count(), 0)
        self.assertEqual(run_day3_alerts(now=at(self.days(1)))["overdue"], 1)   # the 3rd overdue day
        a = self.overdue(n).get()
        self.assertEqual(a.abattoir_id, self.ab_a.abattoir_id)
        self.assertEqual(str(a.record_id), self.rid)
        self.assertIn(f"INV-A: CAR {n} OVERDUE 3 day(s)", a.summary)
        self.assertIn("to the abattoir", a.summary)
        self.assertIn(f"due {self.days(-2).isoformat()}", a.summary)
        self.assertEqual(list(AlertDelivery.objects.filter(alert=a).values_list("recipient_address", flat=True)), [DEV_INBOX])
        self.assertEqual(run_day3_alerts(now=at(self.days(1), 23, 0))["overdue"], 0)      # a second run that night: nothing
        self.assertEqual(run_day3_alerts(now=at(self.days(4)))["overdue"], 0)             # later nights: nothing in this round
        self.assertEqual(self.overdue(n).count(), 1)
        self.assertEqual(AlertDelivery.objects.filter(alert__alert_type="car_overdue_day3").count(), 1)

    def test_a_job_skipped_two_nights_still_alerts_once(self):
        n = self.issued(self.today())
        self.assertEqual(run_day3_alerts(now=at(self.days(2)))["overdue"], 0)             # 2nd overdue day: not yet
        # the nights of day 3 and day 4 are missed (machine off); the next run on day 5 catches up
        self.assertEqual(run_day3_alerts(now=at(self.days(5)))["overdue"], 1)
        self.assertEqual(NcOverdueAlert.objects.get(nc=self.nc(n)).days_overdue, 5)
        self.assertIn("OVERDUE 5 day(s)", self.overdue(n).get().summary)
        self.assertEqual(run_day3_alerts(now=at(self.days(6)))["overdue"], 0)
        self.assertEqual(self.overdue(n).count(), 1)

    def test_a_new_round_alerts_once_more_never_twice_per_round(self):
        n = self.issued(self.days(-3))
        run_day3_alerts()
        self.reply(n)
        self.assertEqual(self.check(n, False, new_due_on=self.days(-3).isoformat())["round_no"], 2)    # 'not effective': round 2
        self.assertEqual(run_day3_alerts()["overdue"], 1)
        self.assertEqual(run_day3_alerts()["overdue"], 0)
        self.reply(n, round_no=2)
        r = self.review(n, self.rm, outcome="returned", text="Not enough (test)", new_due_on=self.days(-4).isoformat())   # round 3
        self.assertEqual((r.status_code, r.json()["round_no"]), (200, 3))
        self.assertEqual(run_day3_alerts()["overdue"], 1)
        run_day3_alerts(), run_day3_alerts(now=at(self.days(9)))
        self.assertEqual(sorted(NcOverdueAlert.objects.filter(nc=self.nc(n)).values_list("round_no", flat=True)), [1, 2, 3])
        self.assertEqual(self.overdue(n).count(), 3)

    def test_a_reply_in_the_current_round_stops_the_alert(self):
        n = self.issued(self.days(-5))
        self.reply(n)                                                       # replied (late): no longer overdue (2.4)
        self.assertEqual(run_day3_alerts()["overdue"], 0)

    def test_withdrawn_and_closed_cars_never_alert(self):
        w = self.issued(self.days(-6))
        self.assertEqual(self.withdraw(w, self.rm).status_code, 200)
        c = self.raise_nc(due_on=self.days(-6).isoformat())["car_number"]
        self.issue(c, recipient_type="supplier", recipient="Invented Feed Co")
        self.assertEqual(self.review(c, self.rm, outcome="closed_no_reply", text="Supplier closed down (test)").status_code, 200)
        u = self.raise_nc(due_on=self.days(-6).isoformat())["car_number"]  # raised, never issued, then withdrawn
        self.assertEqual(self.withdraw(u, self.imi, kind="raised_in_error").status_code, 200)
        out = run_day3_alerts(now=at(self.days(10)))
        self.assertEqual((out["overdue"], out["not_issued"]), (0, 0))
        self.assertEqual(Alert.objects.filter(alert_type__in=["car_overdue_day3", "car_not_issued_day3"]).count(), 0)

    def test_the_south_african_midnight_boundary(self):
        n = self.issued("2027-01-10")                                       # overdue 11, 12, 13 January: the alert on the 13th
        self.assertEqual(run_day3_alerts(now=datetime.datetime(2027, 1, 12, 23, 59, tzinfo=SA))["overdue"], 0)
        self.assertEqual(run_day3_alerts(now=utc(2027, 1, 12, 21, 59))["overdue"], 0)    # 23:59 in South Africa
        self.assertEqual(run_day3_alerts(now=utc(2027, 1, 12, 22, 0))["overdue"], 1)     # 00:00 on the 13th in South Africa
        self.assertEqual(NcOverdueAlert.objects.get(nc=self.nc(n)).alerted_on, datetime.date(2027, 1, 13))

    def test_a_due_date_moved_by_the_manager_counts(self):
        n = self.issued(self.days(-4))
        c = self.car(n)
        self.client.force_login(self.rm.user)
        r = self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/due-change",
                             {"due_on": self.days(3).isoformat(), "reason": "More time agreed (test)"}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(run_day3_alerts()["overdue"], 0)


class A12NotIssuedTests(A12Case):
    def test_not_issued_alerts_once_on_the_3rd_calendar_day_then_overdue_is_its_own_alert(self):
        n = self.raise_nc(due_on=self.today().isoformat())["car_number"]
        raised = self.nc(n).raised_at.astimezone(SA).date()
        self.assertEqual(run_day3_alerts(now=at(raised + datetime.timedelta(days=2), 23, 59))["not_issued"], 0)
        self.assertEqual(run_day3_alerts(now=at(raised + datetime.timedelta(days=3), 0, 0))["not_issued"], 1)
        a = self.not_issued(n).get()
        self.assertIn(f"INV-A: CAR {n} raised {raised.isoformat()}, NOT ISSUED for 3 day(s)", a.summary)
        self.assertEqual(run_day3_alerts(now=at(raised + datetime.timedelta(days=10)))["not_issued"], 0)    # once per CAR
        self.assertEqual(self.issue(n)["outcome"], "accepted")
        out = run_day3_alerts(now=at(self.days(3)))
        self.assertEqual((out["overdue"], out["not_issued"]), (1, 0))
        self.assertEqual(self.not_issued(n).count(), 1)
        self.assertEqual(self.overdue(n).count(), 1)

    def test_a_job_skipped_for_days_still_alerts_not_issued_once(self):
        n = self.raise_nc()["car_number"]
        raised = self.nc(n).raised_at.astimezone(SA).date()
        self.assertEqual(run_day3_alerts(now=at(raised + datetime.timedelta(days=7)))["not_issued"], 1)
        self.assertEqual(NcNotIssuedAlert.objects.get(nc=self.nc(n)).days_not_issued, 7)
        self.assertEqual(run_day3_alerts(now=at(raised + datetime.timedelta(days=8)))["not_issued"], 0)


class A12RecipientsAndMailTests(A12Case):
    def test_the_alert_goes_to_the_regional_manager_of_the_province_only(self):
        RecipientRule.objects.create(alert_type="car_overdue_day3", province="PN", label="Regional manager PN (test)", address="rm-pn@imi-dev.invalid")
        RecipientRule.objects.create(alert_type="car_overdue_day3", province="PS", label="Regional manager PS (test)", address="rm-ps@imi-dev.invalid")
        RecipientRule.objects.create(alert_type="car_not_issued_day3", province="PN", label="RM PN not issued (test)", address="rm-pn-ni@imi-dev.invalid")
        n = self.issued(self.days(-3))
        run_day3_alerts()
        self.assertEqual(sorted(AlertDelivery.objects.filter(alert=self.overdue(n).get()).values_list("recipient_address", flat=True)),
                         sorted([DEV_INBOX, "rm-pn@imi-dev.invalid"]))

    def test_nothing_goes_outside_the_test_address(self):
        RecipientRule.objects.create(alert_type="*", province="PN", label="A real address (test)", address="someone@example.com")
        self.issued(self.days(-3))
        u = self.raise_nc()["car_number"]
        run_day3_alerts(now=at(self.days(3)))
        self.assertEqual(self.not_issued(u).count(), 1)
        run_once()
        to = [t for m in mail.outbox for t in m.to]
        self.assertTrue(to)
        self.assertTrue(all(t.endswith(".invalid") for t in to), to)
        self.assertEqual(set(AlertDelivery.objects.filter(recipient_address="someone@example.com").values_list("state", flat=True)),
                         {"blocked_by_dev_guard"})

    def test_the_alert_names_the_recipient_type_never_a_name_or_the_description(self):
        n = self.issued(self.days(-3), recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk), recipient="Secret Name Inspector")
        run_day3_alerts()
        s = self.overdue(n).get().summary
        self.assertIn("to the FSA staff", s)
        for word in ("Secret Name", "insp2", "Invented finding"):
            self.assertNotIn(word, s)


class A12DatabaseTests(A12Case):
    def _raw_overdue(self, nc, round_no=1, days=3):
        # CHANGED ON PURPOSE (fix batch 6, alerts/0110): the guard now checks the due date against the CAR's current round, so the row
        # carries the South African dates the CARs are issued with (the database's current_date is the UTC date, a day behind 00:00-02:00)
        raw_sql("INSERT INTO alerts_ncoverduealert (row_id, nc_id, record_id, round_no, due_on, days_overdue, alerted_on, recorded_at) "
                "VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, %s, now())", [str(nc.pk), str(nc.record_id), round_no, self.days(-3), days, self.today()])

    def _raw_not_issued(self, nc, days=3):
        raw_sql("INSERT INTO alerts_ncnotissuedalert (row_id, nc_id, record_id, days_not_issued, alerted_on, recorded_at) "
                "VALUES (gen_random_uuid(), %s, %s, %s, current_date, now())", [str(nc.pk), str(nc.record_id), days])

    def test_the_database_refuses_a_second_alert_in_one_round_even_if_two_jobs_run_at_once(self):
        nc = self.nc(self.issued(self.days(-3)))
        self._raw_overdue(nc)
        with self.assertRaises(DatabaseError):
            self._raw_overdue(nc)                                           # unique (CAR, round): a second job at the same moment
        self.assertEqual(Alert.objects.filter(alert_type="car_overdue_day3").count(), 1)
        u = self.nc(self.raise_nc()["car_number"])
        self._raw_not_issued(u)
        with self.assertRaises(DatabaseError):
            self._raw_not_issued(u)                                         # unique (CAR)

    def test_the_database_refuses_an_alert_that_does_not_fit_the_car(self):
        issued = self.nc(self.issued(self.days(-3)))
        raised = self.nc(self.raise_nc()["car_number"])
        w = self.issued(self.days(-3))
        self.withdraw(w, self.rm)
        for label, fn in (("not issued yet", lambda: self._raw_overdue(raised)),
                          ("issued: not 'not issued'", lambda: self._raw_not_issued(issued)),
                          ("not the current round", lambda: self._raw_overdue(issued, round_no=2)),
                          ("only 2 days", lambda: self._raw_overdue(issued, days=2)),
                          ("withdrawn", lambda: self._raw_overdue(self.nc(w)))):
            with self.subTest(label), self.assertRaises(DatabaseError):
                fn()

    def test_the_alert_rows_are_chained_append_only_and_the_chain_checks_clean(self):
        n = self.issued(self.days(-3))
        run_day3_alerts()
        row = NcOverdueAlert.objects.get(nc=self.nc(n))
        self.assertTrue(LedgerEvent.objects.filter(record_id=self.rid, event_type="nc_overdue_alert", ref_id=row.row_id).exists())
        self.assertEqual(chain_problems(self.rid), [])
        for sql in ("UPDATE alerts_ncoverduealert SET days_overdue = 9", "DELETE FROM alerts_ncoverduealert"):
            with self.subTest(sql), self.assertRaises(DatabaseError):
                raw_sql(sql)

    def test_the_alert_never_makes_the_signed_morning_out_of_date(self):
        n = self.issued(self.days(-3))
        self.decide("may")
        r = self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]
        self.assertEqual(r["outcome"], "accepted", r)
        before = self.state()
        run_day3_alerts()
        self.assertEqual(self.overdue(n).count(), 1)
        after = self.state()
        self.assertEqual(after["facts_hash"], before["facts_hash"])
        self.assertFalse(after["out_of_date"])
        self.assertEqual(chain_problems(self.rid), [])


class A12CommandTests(A12Case):
    def test_the_command_runs_once_and_says_what_it_did(self):
        self.issued(self.days(-3))
        out = io.StringIO()
        call_command("run_day3_alerts", stdout=out)
        self.assertIn("overdue alerts written: 1", out.getvalue())
        self.assertIn("not-issued alerts written: 0", out.getvalue())
        out = io.StringIO()
        call_command("run_day3_alerts", stdout=out)
        self.assertIn("overdue alerts written: 0", out.getvalue())
