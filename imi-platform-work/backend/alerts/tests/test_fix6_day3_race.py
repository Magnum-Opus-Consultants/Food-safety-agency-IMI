"""Fix batch 6, item 3 (Codex round 3, P2-2, 19 Nov 2026): the day-3 job read every candidate CAR in one bulk snapshot and inserted
the alerts afterwards. A due-date extension (or a counting reply) committed between that snapshot and the insert produced a FALSE
"OVERDUE" alert with the old due date, and it used up the round's one alert slot, so the correct alert could never be written later.

Now: each candidate is re-read under the CAR day's advisory lock (the lock every CAR writer takes), outside the bulk snapshot, and
written in that same transaction; and the database guard (alerts/0110) refuses an overdue alert whose due date is not the CAR's CURRENT
round due date, whose round has a counting reply, or whose current due date is fewer than 3 South African calendar days before the
alert's date. The race is simulated deterministically: the test's action runs the moment the job's bulk snapshot closes, before any
insert. Invented dates only."""
import contextlib
import datetime
from unittest import mock

from django.db import DatabaseError

from alerts.day3 import run_day3_alerts
from alerts.models import NcOverdueAlert
from ledger import car
from ledger.tests.helpers import SA, now_sa, raw_sql

from .test_a12_day3_alerts import A12Case, at


@contextlib.contextmanager
def between_snapshot_and_insert(action):
    """Runs `action` once, right after the job's bulk snapshot (car.bulk_loaded) is closed and before it writes anything."""
    real = car.bulk_loaded
    done = []

    @contextlib.contextmanager
    def wrapped(ncs):
        with real(ncs):
            yield
        if not done:
            done.append(1)
            action()
    with mock.patch.object(car, "bulk_loaded", wrapped):
        yield


class Fix6Day3RaceTests(A12Case):
    def extend(self, number, due):
        c = self.car(number)
        self.client.force_login(self.rm.user)
        r = self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/due-change",
                             {"due_on": due.isoformat(), "reason": "More time agreed (test)"}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_an_extension_between_the_snapshot_and_the_insert_gives_no_false_alert_and_the_later_alert_still_comes(self):
        n = self.issued(self.days(-3))                                      # 3rd overdue day today: the job would alert
        with between_snapshot_and_insert(lambda: self.extend(n, self.days(7))):
            out = run_day3_alerts()
        self.assertEqual(out["overdue"], 0, out)
        self.assertEqual(NcOverdueAlert.objects.filter(nc=self.nc(n)).count(), 0)          # no false alert, the round's slot is free
        self.assertEqual(self.overdue(n).count(), 0)
        self.assertEqual(run_day3_alerts(now=at(self.days(9)))["overdue"], 0)             # 2nd overdue day of the new date: not yet
        self.assertEqual(run_day3_alerts(now=at(self.days(10)))["overdue"], 1)            # 3rd overdue day of the new date: the real alert
        a = NcOverdueAlert.objects.get(nc=self.nc(n))
        self.assertEqual((a.due_on, a.days_overdue, a.round_no), (self.days(7), 3, 1))
        self.assertIn(f"due {self.days(7).isoformat()}", self.overdue(n).get().summary)

    def test_a_counting_reply_between_the_snapshot_and_the_insert_gives_no_false_alert(self):
        n = self.issued(self.days(-4))
        with between_snapshot_and_insert(lambda: self.reply(n)):
            out = run_day3_alerts()
        self.assertEqual(out["overdue"], 0, out)
        self.assertEqual(NcOverdueAlert.objects.filter(nc=self.nc(n)).count(), 0)

    def test_an_issue_between_the_snapshot_and_the_insert_gives_no_not_issued_alert(self):
        n = self.raise_nc(due_on=self.days(5).isoformat())["car_number"]
        raised = self.nc(n).raised_at.astimezone(SA).date()
        with between_snapshot_and_insert(lambda: self.issue(n)):
            out = run_day3_alerts(now=at(raised + datetime.timedelta(days=3)))
        self.assertEqual((out["not_issued"], out["refused"]), (0, 0), out)
        self.assertEqual(self.not_issued(n).count(), 0)

    def test_the_job_still_alerts_normally(self):
        n = self.issued(self.days(-3))
        self.assertEqual(run_day3_alerts()["overdue"], 1)
        a = NcOverdueAlert.objects.get(nc=self.nc(n))
        self.assertEqual((a.due_on, a.days_overdue, a.alerted_on), (self.days(-3), 3, self.today()))


class Fix6Day3GuardTests(A12Case):
    """The database on its own (alerts/0110), by direct SQL: the guard checks the CAR's CURRENT round."""

    def _raw(self, nc, due, alerted, days=None, round_no=1):
        days = (alerted - due).days if days is None else days
        raw_sql("INSERT INTO alerts_ncoverduealert (row_id, nc_id, record_id, round_no, due_on, days_overdue, alerted_on, recorded_at) "
                "VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, %s, now())", [str(nc.pk), str(nc.record_id), round_no, due, days, alerted])

    def rm_extend(self, number, due):
        c = self.car(number)
        self.client.force_login(self.rm.user)
        r = self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/due-change",
                             {"due_on": due.isoformat(), "reason": "More time agreed (test)"}, content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_refused_when_the_current_due_date_is_not_yet_3_days_past(self):
        n = self.issued(self.days(-3))
        self.rm_extend(n, self.days(7))                                     # the current round is now due in 7 days
        nc = self.nc(n)
        for label, due, days in (("the old (stale) due date", self.days(-3), 3), ("the current due date, not yet due", self.days(7), 3)):
            with self.subTest(label), self.assertRaises(DatabaseError):
                self._raw(nc, due, self.today(), days=days)
        self.assertEqual(NcOverdueAlert.objects.filter(nc=nc).count(), 0)

    def test_refused_when_only_2_days_have_passed_by_the_alert_date(self):
        nc = self.nc(self.issued(self.days(-2)))
        with self.assertRaises(DatabaseError):
            self._raw(nc, self.days(-2), self.today(), days=3)              # claims 3 days; the dates say 2

    def test_refused_when_the_round_has_a_counting_reply(self):
        n = self.issued(self.days(-4))
        self.reply(n)
        with self.assertRaises(DatabaseError):
            self._raw(self.nc(n), self.days(-4), self.today())

    def test_accepted_when_it_fits_the_current_round(self):
        n = self.issued(self.days(-3))
        self._raw(self.nc(n), self.days(-3), self.today())
        self.assertEqual(NcOverdueAlert.objects.filter(nc=self.nc(n)).count(), 1)
        m = self.issued(self.days(-9))
        self.rm_extend(m, self.days(-4))                                    # an extension that is itself overdue 4 days
        with self.assertRaises(DatabaseError):
            self._raw(self.nc(m), self.days(-9), self.today())              # the original date is not the current one
        self._raw(self.nc(m), self.days(-4), self.today())
        self.assertEqual(NcOverdueAlert.objects.get(nc=self.nc(m)).due_on, self.days(-4))
