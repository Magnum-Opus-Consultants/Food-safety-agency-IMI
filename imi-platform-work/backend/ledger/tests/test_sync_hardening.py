"""Item 12: sync hardening on the server. The clock rule (R17), ledger order = order of ARRIVAL, the South African date at
midnight, and 503 + Retry-After when the database cannot be reached (the phone keeps its outbox and tries again)."""
import datetime
import uuid
from unittest import mock

from django.db import OperationalError
from django.test import TestCase

from ledger.models import Entry, LedgerEvent, MessageReceipt
from ledger.state import current_values

from .helpers import SA, entry_msg, iso, make_world, msg, now_sa, open_msg, record_id_for, results, sync


class ClockTests(TestCase):
    def setUp(self):
        make_world(self)
        self.rid = record_id_for(self.ab_a, now_sa().date())
        results(sync(self, self.insp1, self.dev1, [open_msg(self)]))

    def test_a_phone_clock_3_hours_behind_is_corrected_and_flagged(self):
        """R17: the phone's times are corrected by the measured difference and flagged for the regional manager."""
        behind = now_sa() - datetime.timedelta(hours=3)
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        m["entered_at"] = iso(behind - datetime.timedelta(minutes=2))       # typed 2 minutes before sending, by the phone's clock
        r = results(sync(self, self.insp1, self.dev1, [m], device_time=behind))[0]
        self.assertEqual(r["outcome"], "accepted")
        rec = MessageReceipt.objects.get(message_id=m["message_id"])
        self.assertEqual(rec.clock_flag, "corrected")
        self.assertAlmostEqual(rec.clock_skew_ms / 3600000, 3, delta=0.01)
        e = Entry.objects.get(message_id=m["message_id"])
        self.assertLess(abs((e.entered_at - (now_sa() - datetime.timedelta(minutes=2))).total_seconds()), 30)

    def test_a_phone_clock_within_5_minutes_is_trusted(self):
        dev_time = now_sa() + datetime.timedelta(minutes=4)
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        m["entered_at"] = iso(dev_time - datetime.timedelta(minutes=1))
        results(sync(self, self.insp1, self.dev1, [m], device_time=dev_time))
        rec = MessageReceipt.objects.get(message_id=m["message_id"])
        self.assertIsNone(rec.clock_flag)
        self.assertEqual(Entry.objects.get(message_id=m["message_id"]).entered_at, datetime.datetime.fromisoformat(m["entered_at"]))

    def test_an_entry_time_in_the_future_is_flagged(self):
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        m["entered_at"] = iso(now_sa() + datetime.timedelta(hours=2))
        results(sync(self, self.insp1, self.dev1, [m]))
        self.assertEqual(MessageReceipt.objects.get(message_id=m["message_id"]).clock_flag, "future")

    def test_ledger_order_is_the_order_of_arrival_not_the_phone_clock(self):
        """R17 / design 5.4: what arrives LATER is later, whatever the phone clock says."""
        late_clock = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "no"})
        late_clock["entered_at"] = iso(now_sa())
        early_clock = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        early_clock["entered_at"] = iso(now_sa() - datetime.timedelta(minutes=3))
        results(sync(self, self.insp1, self.dev1, [late_clock]))
        results(sync(self, self.insp1, self.dev1, [early_clock]))        # arrives second, though "typed" earlier
        from ledger.models import DailyRecord
        self.assertEqual(current_values(DailyRecord.objects.get(pk=self.rid))["pre.floor#1"], {"answer": "yes"})
        seqs = {str(e.ref_id): e.chain_seq for e in LedgerEvent.objects.filter(record_id=self.rid)}
        a = Entry.objects.get(message_id=late_clock["message_id"]).entry_id
        b = Entry.objects.get(message_id=early_clock["message_id"]).entry_id
        self.assertLess(seqs[str(a)], seqs[str(b)])


class MidnightTests(TestCase):
    """11h twin (server side): the South African date, no summer time. 23:59:20 is still the day; 00:00:20 is the next."""

    def setUp(self):
        make_world(self)

    def test_the_day_belongs_to_the_south_african_date(self):
        for utc, sa_date in ((datetime.datetime(2026, 11, 12, 21, 59, 20, tzinfo=datetime.timezone.utc), datetime.date(2026, 11, 12)),
                             (datetime.datetime(2026, 11, 12, 22, 0, 20, tzinfo=datetime.timezone.utc), datetime.date(2026, 11, 13))):
            with self.subTest(utc=utc), mock.patch("django.utils.timezone.now", return_value=utc):
                m = open_msg(self, date=sa_date, shift=f"Night {utc.hour}")
                m["entered_at"] = utc.isoformat()
                r = results(sync(self, self.insp1, self.dev1, [m], device_time=utc.astimezone(SA)))[0]
                self.assertEqual(r["outcome"], "accepted", r)
                wrong = open_msg(self, date=sa_date - datetime.timedelta(days=1), shift=f"Wrong {utc.hour}")
                wrong["entered_at"] = utc.isoformat()
                r = results(sync(self, self.insp1, self.dev1, [wrong], device_time=utc.astimezone(SA)))[0]
                self.assertEqual(r["reason_code"], "wrong_date")


class DatabaseDownTests(TestCase):
    def setUp(self):
        make_world(self)

    def test_503_with_retry_after_when_the_database_cannot_be_reached(self):
        with mock.patch("ledger.views.process_call", side_effect=OperationalError("connection refused")):
            r = sync(self, self.insp1, self.dev1, [open_msg(self)])
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r["Retry-After"], "30")
        self.assertNotIn("connection refused", r.content.decode())    # no database error text reaches the phone
