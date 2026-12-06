"""Review decision D8 (13 Nov 2026), decided on technical grounds, written before the change.

A second inspector who joins a night shift AFTER midnight got a NEW day record for the new date (the phone works the date out
itself), so one shift had two records. Now the server lists the open days (today's and yesterday's records, Morning not yet
closed) of the abattoirs the caller works at, and the phone's open-day screen offers "join the open day" from that list before
it makes a new record. GET /api/v1/open-days, for the people who hold the inspector's permission (sync.morning)."""
import base64
import datetime

from ledger.models import DailyRecord

from .helpers import SA, iso, now_sa, open_msg, record_id_for, results, sync
from .test_decisions import MorningCase

SIG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()


class OpenDaysTests(MorningCase):
    def listing(self, who):
        self.client.force_login(who.user)
        return self.client.get("/api/v1/open-days")

    def open_past(self, who, dev, date, shift="Night shift", ab=None):
        m = open_msg(self, abattoir=ab, date=date, shift=shift)
        m["entered_at"] = iso(datetime.datetime.combine(date, datetime.time(22, 0), tzinfo=SA))
        r = results(sync(self, who, dev, [m]))[0]
        self.assertEqual(r["outcome"], "accepted", r)
        return record_id_for(ab or self.ab_a, date, shift)

    def test_the_list_has_todays_open_day_with_who_opened_it(self):
        r = self.listing(self.insp2)
        self.assertEqual(r.status_code, 200)
        days = r.json()["open_days"]
        self.assertEqual([d["record_id"] for d in days], [self.rid])
        d = days[0]
        self.assertEqual((d["abattoir_code"], d["shift"], d["record_date"]), ("INV-A", "Shift 1", now_sa().date().isoformat()))
        self.assertEqual(d["opened_by"], "insp1 (invented)")
        self.assertIn("form_version_id", d)
        self.assertIn(d["morning_state"], ("in_progress", "not_started"))

    def test_yesterdays_open_night_shift_is_listed_for_the_second_inspector(self):
        yesterday = now_sa().date() - datetime.timedelta(days=1)
        night = self.open_past(self.insp1, self.dev1, yesterday)
        ids = [d["record_id"] for d in self.listing(self.insp2).json()["open_days"]]
        self.assertIn(night, ids)
        self.assertIn(self.rid, ids)
        self.assertEqual(ids[0], night)                                   # newest opened first (the night shift was opened last here)

    def test_a_day_older_than_yesterday_is_not_offered(self):
        old = self.open_past(self.insp1, self.dev1, now_sa().date() - datetime.timedelta(days=2), shift="Old")
        self.assertNotIn(old, [d["record_id"] for d in self.listing(self.insp2).json()["open_days"]])

    def test_a_day_whose_morning_is_closed_is_not_offered(self):
        self.decide("may")
        st = self.state()
        self.send("morning.close", {"signature_png": SIG, "facts_hash": st["facts_hash"]})
        self.assertEqual(self.listing(self.insp2).json()["open_days"], [])

    def test_only_the_callers_own_abattoirs_are_listed(self):
        self.assertEqual(self.listing(self.insp3).json()["open_days"], [])        # inspector at abattoir C sees nothing of A
        other = self.open_past(self.insp3, self.dev3, now_sa().date(), shift="C day", ab=self.ab_c)
        self.assertEqual([d["record_id"] for d in self.listing(self.insp3).json()["open_days"]], [other])

    def test_it_can_be_narrowed_to_one_abattoir(self):
        self.client.force_login(self.insp1.user)
        r = self.client.get(f"/api/v1/open-days?abattoir_id={self.ab_a.abattoir_id}")
        self.assertEqual([d["record_id"] for d in r.json()["open_days"]], [self.rid])
        self.assertEqual(self.client.get("/api/v1/open-days?abattoir_id=not-a-uuid").status_code, 400)

    def test_people_without_the_inspectors_permission_and_signed_out_callers_are_refused(self):
        for who in (self.rm, self.arm, self.imi, self.peo):
            self.assertEqual(self.listing(who).status_code, 403, who.login_name)
        self.client.logout()
        self.assertIn(self.client.get("/api/v1/open-days").status_code, (401, 403))

    def test_the_list_never_names_a_day_that_has_not_come(self):
        self.assertTrue(all(d["record_date"] <= now_sa().date().isoformat() for d in self.listing(self.insp2).json()["open_days"]))
        self.assertEqual(DailyRecord.objects.count(), 1)                 # asking for the list makes no record
