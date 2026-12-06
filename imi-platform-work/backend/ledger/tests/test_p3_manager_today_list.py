"""Second round, item 5 (19 Nov 2026): the manager's 'Today's mornings' list (GET /api/v1/manager/today) built the WHOLE day picture of
every record, including the CAR list of the day (car_state: about ten database questions per CAR), which that list never shows: no field
of the list and no other part of the picture reads it (`out["cars"]` is only written, in carviews.car_state). On the crowded development
database the list took more than 20 seconds for the regional manager (two walks timed out on it). car_state is now left out of the LIST
views (LIST_SKIPPED_HOOKS, as the Follow-up box already is); the record state of ONE day (phone, ledger view) is unchanged.
The list's output must be IDENTICAL, for every viewer, on a mixed set of days; and its cost per CAR of a day must drop from about 13
questions to at most 3 (not to 0: see the report)."""
import json

from django.db import connection
from django.test.utils import CaptureQueriesContext

from ledger import carviews, state

from .helpers import full_morning_msgs, msg, now_sa, open_msg, record_id_for, results, sync
from .test_p3_register_c_needs import NeedsCase


class TodayListCase(NeedsCase):
    def today(self, who, with_cars):
        skipped = list(state.LIST_SKIPPED_HOOKS)
        if with_cars and carviews.car_state in state.LIST_SKIPPED_HOOKS:
            state.LIST_SKIPPED_HOOKS.remove(carviews.car_state)
        try:
            self.client.force_login(who.user)
            with CaptureQueriesContext(connection) as c:
                r = self.client.get("/api/v1/manager/today")
            self.assertEqual(r.status_code, 200, r.content)
            return r.json(), len(c)
        finally:
            state.LIST_SKIPPED_HOOKS[:] = skipped

    def other_day(self, shift, late_hours=0, stop=False):
        rid = record_id_for(self.ab_a, now_sa().date(), shift)
        results(sync(self, self.insp1, self.dev1, [open_msg(self, shift=shift)]))
        results(sync(self, self.insp1, self.dev1, full_morning_msgs(self, rid)))
        if late_hours:
            m = msg("entry.set", rid, {"item_key": "pre.soap", "slot": 1, "answer": "no"}, form_version=self.v1.pk,
                    entered=now_sa().replace(microsecond=0) - __import__("datetime").timedelta(hours=late_hours))
            results(sync(self, self.insp1, self.dev1, [m]))
        if stop:
            keep = self.rid
            self.rid = rid
            self.assertEqual(self.decide("not", reasons="Sterilizer broken (test)")["outcome"], "accepted")
            self.rid = keep
        return rid


class TodayListSameOutputTests(TodayListCase):
    def test_the_list_is_identical_with_and_without_the_day_car_list_for_every_viewer(self):
        self.world()                                  # today: CARs of every kind, an open Critical (its hold), withdrawn, closed
        self.on_today()
        self.correct(self.raise_nc(level="Minor", due_on=self.due)["car_number"], level="Critical", immediate_action="Held (test)")
        self.other_day("Shift 2", stop=True)          # a day with a NOT decision (stop)
        self.other_day("Shift 3", late_hours=30)      # a day with a late line
        for who in (self.rm, self.arm, self.ho, self.imi, self.vet_a):
            with self.subTest(who=who.login_name):
                new, _ = self.today(who, with_cars=False)
                old, _ = self.today(who, with_cars=True)
                self.assertEqual(json.dumps(new, sort_keys=True), json.dumps(old, sort_keys=True))
                self.assertGreaterEqual(len(new["records"]), 3)
        fields = self.today(self.rm, with_cars=False)[0]["records"]
        self.assertTrue(any(r["open_holds"] for r in fields), "the open Critical's hold is still counted")
        self.assertTrue(any(r["morning_state"] == "decided_not" for r in fields), "the stop is still shown")
        self.assertTrue(any(r["late_count"] for r in fields), "the late line is still shown")


class TodayListCostTests(TodayListCase):
    def test_the_cost_of_the_list_per_car_of_the_day_drops(self):
        _, q1 = self.today(self.rm, with_cars=False)
        for _ in range(8):
            self.raise_nc(level="Minor", due_on=self.due)
        _, q2 = self.today(self.rm, with_cars=False)
        _, q_old = self.today(self.rm, with_cars=True)
        # what is left per CAR (3 questions: the list of the day's non-conformances in morning_extra reads each CAR's current wording)
        # is NOT removed in this round (see the report: plan for a full bulk read); the CAR list of the day (about 10 per CAR) is
        self.assertLessEqual(q2 - q1, 3 * 8, "at most 3 questions per extra CAR are left")
        self.assertGreaterEqual(q_old - q2, 7 * 8, "the day's CAR list (several questions per CAR) is no longer built for the list")

    def test_the_record_state_of_one_day_still_holds_its_cars(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.assertIn(n, [c["car_number"] for c in self.state()["cars"]])
