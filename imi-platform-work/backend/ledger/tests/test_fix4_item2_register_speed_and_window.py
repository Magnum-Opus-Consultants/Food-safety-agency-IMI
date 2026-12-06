"""Fix batch 4 (19 Nov 2026), item 2: the CAR register (`GET /api/v1/cars/register`) stays fast with thousands of CARs.

Fable 17 Nov 2026 P3-7 (still open): the register asked the database about 15 questions PER CAR, for every CAR in scope, with no window;
on the crowded development database the IMI manager's national register took longer than the walks' 20 s wait (18 Nov). A technical fix,
NOT a product change:
(1) the rows of all the CARs listed are read in bulk (car.bulk_loaded), so the number of database questions does not grow with the
    number of CARs; every row is IDENTICAL to the one the old per-CAR path builds (same testids, same permissions, same name rule);
(2) a date window by default: CARs raised in the last 90 days (by the day record's date), PLUS every older CAR that is still open
    (neither closed nor withdrawn), so an old overdue CAR never drops off the manager's screen; `older=1` ("show older") lists them all.
    A date_from or date_to the caller sends replaces the default window.
Invented data only."""
import datetime
import json
import uuid

from django.db import connection
from django.test.utils import CaptureQueriesContext

from ledger.carviews import register_row
from ledger.models import DailyRecord, NonConformance

from .helpers import now_sa, record_id_for
from .test_car_a14_vet_check import A14Case
from .test_car_a9_rm_correction import A9Case
from . import test_followup_box_speed as _box
from .test_followup_box_speed import FollowUpSpeedCase


class RegisterCase(FollowUpSpeedCase, A9Case, A14Case):
    def mix(self):
        """Every kind of CAR the register shows (the Follow-up box's mix of earlier CARs and today's), plus a Critical with its built
        hold, a CAR corrected by the regional manager (A9: corrected level, Revision 1, Critical open by correction) and a vet's check
        (A14)."""
        m = _box.FollowUpSameContentTests.build_mix(self)          # the Follow-up box's mix (borrowed, its tests are not re-run)
        m["critical_hold"] = self.raise_nc(level="Critical", immediate_action="Line stopped (test)", due_on=self.due)["car_number"]
        m["corrected"] = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.assertEqual(self.issue(m["corrected"])["outcome"], "accepted")
        r = self.correct(m["corrected"], level="Critical", immediate_action="Line stopped after all (test)")
        self.assertEqual(r.status_code, 200, r.content)
        m["vet_checked"] = self.ready_major()
        self.assertEqual(self.vet_check(m["vet_checked"], True).status_code, 200)
        return m

    def reg(self, who, q=""):
        self.client.force_login(who.user)
        with CaptureQueriesContext(connection) as c:
            r = self.client.get("/api/v1/cars/register" + q)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json(), len(c)

    def old_rows(self, who, external=False):
        """The register's rows built one CAR at a time (the code path before the fix), every CAR of the test abattoirs."""
        ncs = (NonConformance.objects.filter(record__abattoir__in=[self.ab_a]).select_related("record__abattoir", "raised_by")
               .order_by("record__record_date", "raised_at", "car_number"))
        return [register_row(n, who, external) for n in ncs]


class RegisterQueryCountTests(RegisterCase):
    def test_the_number_of_database_questions_does_not_grow_with_the_number_of_cars(self):
        self.mix()
        body1, q1 = self.reg(self.imi)
        self.on_old_day()
        for _ in range(4):
            self.open_major()
            self.closed_minor()
        self.raise_nc(level="Critical", immediate_action="Line stopped (test)", due_on=self.due)
        self.on_today()
        body2, q2 = self.reg(self.imi)
        self.assertGreater(len(body2["rows"]), len(body1["rows"]) + 8)
        self.assertEqual(q2, q1, "the register must read its CARs' rows in bulk, not one CAR at a time")
        self.assertLessEqual(q2, 45)


class RegisterSameContentTests(RegisterCase):
    def test_every_row_is_identical_to_the_old_per_car_path_for_every_viewer_and_the_external_print(self):
        self.mix()
        for who, external in ((self.imi, False), (self.rm, False), (self.arm, False), (self.ho, False), (self.rm, True)):
            with self.subTest(who=who.login_name, external=external):
                body, _ = self.reg(who, "?for=external" if external else "")
                old = self.old_rows(who, external)
                self.assertEqual(json.dumps(body["rows"], sort_keys=True), json.dumps(old, sort_keys=True))

    def test_the_fsa_staff_name_rule_holds_in_the_bulk_register(self):
        m = self.mix()
        n = m["fsa_staff"]
        for who, shown in ((self.rm, True), (self.imi, True), (self.arm, False), (self.ho, False)):
            with self.subTest(who=who.login_name):
                row = next(r for r in self.reg(who)[0]["rows"] if r["N2"] == n)
                self.assertEqual(self.insp2.display_name in row["recipient"], shown, row["recipient"])
        row = next(r for r in self.reg(self.rm, "?for=external")[0]["rows"] if r["N2"] == n)
        self.assertEqual(row["recipient"], "FSA staff")


class RegisterWindowTests(RegisterCase):
    def setUp(self):
        super().setUp()
        self.long_ago = now_sa().date() - datetime.timedelta(days=120)
        self.ancient = DailyRecord.objects.create(record_id=uuid.UUID(record_id_for(self.ab_a, self.long_ago)), abattoir=self.ab_a,
                                                  record_date=self.long_ago, shift="Shift 1", form_version=self.v1, opened_by=self.insp1)

    def on_ancient_day(self):
        self.rid = str(self.ancient.pk)

    def test_by_default_the_last_90_days_and_every_older_open_car_and_show_older_lists_all(self):
        self.on_ancient_day()
        old_closed = self.closed_minor()
        old_open = self.open_major()
        old_withdrawn = self.raise_nc(due_on=self.due)["car_number"]
        self.assertEqual(self.withdraw(old_withdrawn, self.rm, kind="raised_in_error").status_code, 200)
        self.on_today()
        new_closed = self.closed_minor()
        body, _ = self.reg(self.imi)
        shown = [r["N2"] for r in body["rows"]]
        self.assertIn(new_closed, shown)
        self.assertIn(old_open, shown)                 # an old CAR still open never drops off the manager's screen
        self.assertNotIn(old_closed, shown)
        self.assertNotIn(old_withdrawn, shown)
        w = body["window"]
        self.assertEqual((w["days"], w["older_shown"], w["from"]), (90, False, (now_sa().date() - datetime.timedelta(days=90)).isoformat()))
        body, _ = self.reg(self.imi, "?older=1")
        shown = [r["N2"] for r in body["rows"]]
        for n in (old_closed, old_open, old_withdrawn, new_closed):
            self.assertIn(n, shown)
        self.assertTrue(body["window"]["older_shown"])

    def test_a_date_the_caller_sends_replaces_the_default_window(self):
        self.on_ancient_day()
        old_closed = self.closed_minor()
        self.on_today()
        body, _ = self.reg(self.imi, f"?date_from={self.long_ago.isoformat()}&date_to={self.long_ago.isoformat()}")
        self.assertEqual([r["N2"] for r in body["rows"]], [old_closed])
        self.assertIsNone(body["window"]["from"])

    def test_the_filters_still_work_inside_the_window(self):
        self.on_ancient_day()
        old_open = self.open_major()
        self.on_today()
        self.closed_minor()
        body, _ = self.reg(self.imi, "?status=issued")
        self.assertEqual([r["N2"] for r in body["rows"]], [old_open])
        body, _ = self.reg(self.arm, "?older=yes")              # any value other than 1 keeps the default window
        self.assertFalse(body["window"]["older_shown"])
