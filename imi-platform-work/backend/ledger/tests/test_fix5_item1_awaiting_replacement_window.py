"""Fix batch 5 (19 Nov 2026), item 1 (Fable re-check of fix batch 4, P3-1): an old CAR withdrawn "to be replaced" and NOT replaced yet
stays on the manager's default register.

The register (`GET /api/v1/cars/register`) opens on the last 90 days (by the day record's date) plus every older CAR that is still open.
Before this fix "still open" meant "neither withdrawn nor closed", so a CAR withdrawn "to be replaced" whose replacement was never raised
fell off the default register once its day was more than 90 days old, although it still waits for the inspector's new CAR (the phone's
Follow-up box keeps showing it: "withdrawn to be replaced: awaiting replacement"). Now such a CAR counts as still open, with the SAME
test of "replaced" the Follow-up box and car.replaced_by use (a later CAR of the SAME abattoir naming it, not flagged). Once it is
replaced it may drop off (the replacement is a CAR of its own and follows the window). Invented data only."""
import datetime
import uuid

from ledger.models import DailyRecord

from .helpers import now_sa, record_id_for
from .test_fix4_item2_register_speed_and_window import RegisterCase


class AwaitingReplacementWindowTests(RegisterCase):
    def setUp(self):
        super().setUp()
        self.long_ago = now_sa().date() - datetime.timedelta(days=120)
        self.ancient = DailyRecord.objects.create(record_id=uuid.UUID(record_id_for(self.ab_a, self.long_ago)), abattoir=self.ab_a,
                                                  record_date=self.long_ago, shift="Shift 1", form_version=self.v1, opened_by=self.insp1)

    def on_ancient_day(self):
        self.rid = str(self.ancient.pk)

    def shown(self, who=None, q=""):
        return [r["N2"] for r in self.reg(who or self.imi, q)[0]["rows"]]

    def test_an_old_car_withdrawn_to_be_replaced_and_not_replaced_stays_on_the_default_register(self):
        self.on_ancient_day()
        awaiting = self.open_major()
        self.assertEqual(self.withdraw(awaiting, self.rm).status_code, 200)                       # "to be replaced", nobody raised it
        closed_awaiting = self.closed_minor()                                                      # closed, THEN withdrawn to be replaced
        self.assertEqual(self.withdraw(closed_awaiting, self.imi).status_code, 200)
        in_error = self.open_major()
        self.assertEqual(self.withdraw(in_error, self.rm, kind="raised_in_error").status_code, 200)
        self.on_today()
        for who in (self.imi, self.rm, self.arm):
            with self.subTest(who=who.login_name):
                shown = self.shown(who)
                self.assertIn(awaiting, shown)
                self.assertIn(closed_awaiting, shown)           # withdrawn wins over closed: it still waits for its replacement
                self.assertNotIn(in_error, shown)               # raised in error: nothing to wait for, drops off as before
        row = next(r for r in self.reg(self.imi)[0]["rows"] if r["N2"] == awaiting)
        self.assertIn("awaiting_replacement", row["flags"])

    def test_once_replaced_and_the_replacement_closed_both_drop_off(self):
        self.on_ancient_day()
        old = self.open_major()
        self.assertEqual(self.withdraw(old, self.rm).status_code, 200)
        self.on_today()
        self.assertIn(old, self.shown())                            # waiting for its replacement
        self.on_ancient_day()
        rep = self.raise_nc(level="Minor", due_on=self.due, replaces_car_ref=old)
        self.assertNotIn("replaces_unknown", rep["flags"])
        rep = rep["car_number"]
        self.assertEqual(self.issue(rep)["outcome"], "accepted")
        self.assertEqual(self.reply(rep)["outcome"], "accepted")
        self.assertEqual(self.review(rep, self.arm).status_code, 200)
        self.on_today()
        shown = self.shown()
        self.assertNotIn(old, shown)                                # replaced: nothing to wait for
        self.assertNotIn(rep, shown)                                # the replacement is closed and old
        shown = self.shown(q="?older=1")
        self.assertIn(old, shown)
        self.assertIn(rep, shown)

    def test_a_replacement_at_another_abattoir_does_not_count_the_car_still_waits(self):
        self.on_ancient_day()
        old = self.open_major()
        self.assertEqual(self.withdraw(old, self.rm).status_code, 200)
        rid_c = record_id_for(self.ab_c, now_sa().date())
        DailyRecord.objects.create(record_id=uuid.UUID(rid_c), abattoir=self.ab_c, record_date=now_sa().date(), shift="Shift 1",
                                   form_version=self.v1, opened_by=self.insp3)
        self.rid = rid_c
        r = self.raise_nc(who=self.insp3, dev=self.dev3, replaces_car_ref=old)     # a hand-made call at abattoir C naming A's CAR
        self.assertIn("replaces_unknown", r["flags"])
        self.on_today()
        self.assertIn(old, self.shown())
