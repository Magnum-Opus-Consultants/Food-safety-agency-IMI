"""Review finding F-S6 (13 Nov 2026): a day could be opened for a date that has not come yet. Written before the fix; failed.

The opening date was compared only with the entry time the PHONE claims. A phone that sends an honest clock reading but a
claimed entry time in the future (a fault, or on purpose) opened a day record for tomorrow or later, and could fill and
decide it today. The receipt was flagged 'future', but the record stood. A day belongs to the South African date at the
moment it was opened (design 5.5): that can be today or, for a phone that was offline, an earlier day; never a later one."""
import datetime

from django.test import TestCase

from ledger.models import DailyRecord

from .helpers import make_world, now_sa, open_msg, results, sync


class FutureDayTests(TestCase):
    def setUp(self):
        make_world(self)

    def open_on(self, days):
        d = now_sa() + datetime.timedelta(days=days)
        m = open_msg(self, date=d.date(), shift="Review")
        m["entered_at"] = d.isoformat(timespec="seconds")              # the phone CLAIMS it was entered then
        return results(sync(self, self.insp1, self.dev1, [m]))[0]         # the phone's clock reading itself is honest (now)

    def test_a_day_dated_after_today_is_refused(self):
        for days in (1, 2, 30):
            r = self.open_on(days)
            self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "wrong_date"), (days, r))
        self.assertEqual(DailyRecord.objects.count(), 0)

    def test_today_and_an_earlier_day_from_an_offline_phone_are_still_accepted(self):
        self.assertEqual(self.open_on(0)["outcome"], "accepted")
        self.assertEqual(self.open_on(-2)["outcome"], "accepted")       # offline for two days: nothing is lost (design 5.1)
