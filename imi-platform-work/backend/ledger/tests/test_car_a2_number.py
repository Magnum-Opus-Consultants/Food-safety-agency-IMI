"""Batch A part 1, item A2 (design addendum 11 v2.5, section 2.2.1; brief 12): the CAR number.

`YYMMDD-PPPPPP-AA-NNN` from the RECORD date, the abattoir's prefix (made at its first raise if missing), a counter per abattoir + date
across all shifts, under a lock on abattoir + date; a clash takes the next number; a raise is never refused for its number (R-N2).
Invented data only."""
import datetime
import re
import threading
import time
import uuid

import psycopg
from django.db import DatabaseError, IntegrityError, connection
from django.test import TestCase

from ledger.models import CarCounter, CarPrefix, DailyRecord, MessageReceipt, NcDetail, NonConformance
from ledger.sync import _locks_before_record

from .helpers import full_morning_msgs, make_world, msg, now_sa, open_msg, raw_sql, record_id_for, results, sync

PATTERN = re.compile(r"^(\d{6})-(A\d{5})-([A-Z]{2})-(\d{3,4})$")


class A2Case(TestCase):
    def setUp(self):
        make_world(self)
        self.today = now_sa().date()
        self.rid = self.open(self.ab_a, self.insp1, self.dev1, "Shift 1")

    def open(self, ab, who, dev, shift):
        rid = record_id_for(ab, self.today, shift)
        r = results(sync(self, who, dev, [open_msg(self, abattoir=ab, shift=shift)]))[0]
        assert r["outcome"] == "accepted", r
        return rid

    def raise_on(self, rid, who, dev, area="Slaughter floor", level="Minor", entered=None, device_time=None):
        p = {"area": area, "category": "Hygiene", "level": level, "description": "Invented finding (test)"}
        if level != "Minor":
            p["immediate_action"] = "Invented action (test)"
        r = results(sync(self, who, dev, [msg("nc.raise", rid, p, form_version=self.v1.pk, entered=entered)], device_time=device_time))[0]
        self.assertEqual(r["outcome"], "accepted", r)
        return r["car_number"]


class A2NumberTests(A2Case):
    def test_the_number_is_record_date_prefix_area_running_number_and_is_written_twice(self):
        n = self.raise_on(self.rid, self.insp1, self.dev1, area="Evisceration")
        m = PATTERN.match(n)
        self.assertIsNotNone(m, n)
        self.assertEqual((m.group(1), m.group(3), m.group(4)), (self.today.strftime("%y%m%d"), "EV", "001"))
        self.assertEqual(NonConformance.objects.get().car_number, n)
        self.assertEqual(NcDetail.objects.get().car_ref, n)
        self.assertLessEqual(len(n), 21)

    def test_two_shifts_of_one_abattoir_share_one_counter_across_areas(self):
        rid2 = self.open(self.ab_a, self.insp2, self.dev2, "Shift 2")
        a = self.raise_on(self.rid, self.insp1, self.dev1, area="Lairage")
        b = self.raise_on(rid2, self.insp2, self.dev2, area="Lairage")
        c = self.raise_on(self.rid, self.insp1, self.dev1, area="Chiller")
        self.assertEqual([PATTERN.match(x).group(4) for x in (a, b, c)], ["001", "002", "003"])
        self.assertEqual(len({a, b, c}), 3)

    def test_two_abattoirs_on_the_same_day_differ(self):
        ridc = self.open(self.ab_c, self.insp3, self.dev3, "Shift 1")
        a = self.raise_on(self.rid, self.insp1, self.dev1, area="Lairage")
        c = self.raise_on(ridc, self.insp3, self.dev3, area="Lairage")
        self.assertNotEqual(a, c)
        self.assertNotEqual(PATTERN.match(a).group(2), PATTERN.match(c).group(2))     # each abattoir its own prefix
        self.assertEqual((PATTERN.match(a).group(4), PATTERN.match(c).group(4)), ("001", "001"))

    def test_an_abattoir_without_a_prefix_gets_one_at_its_first_raise(self):
        self.assertFalse(CarPrefix.objects.filter(abattoir=self.ab_a).exists())
        a = self.raise_on(self.rid, self.insp1, self.dev1)
        p = CarPrefix.objects.get(abattoir=self.ab_a).prefix
        self.assertEqual(PATTERN.match(a).group(2), p)
        self.assertLessEqual(len(p), 6)
        b = self.raise_on(self.rid, self.insp1, self.dev1)
        self.assertEqual(PATTERN.match(b).group(2), p)                     # never changes
        self.assertEqual(CarPrefix.objects.filter(abattoir=self.ab_a).count(), 1)

    def test_a_forced_clash_takes_the_next_number(self):
        first = self.raise_on(self.rid, self.insp1, self.dev1, area="Lairage")
        prefix = PATTERN.match(first).group(2)
        taken = f"{self.today.strftime('%y%m%d')}-{prefix}-LA-002"          # someone already holds the next number
        rc = MessageReceipt.objects.create(message_id=uuid.uuid4(), device=self.dev1, person=self.insp1, msg_type="test.sql",
                                           record_id=self.rid, content_hash="x", outcome="accepted", result={})
        raw_sql("INSERT INTO ledger_nonconformance (nc_id, message_id, record_id, car_number, area, category, level, description,"
                " immediate_action, raised_by_id, raised_at) VALUES (gen_random_uuid(), %s, %s, %s, 'Lairage', 'c', 'Minor', 'd', NULL, %s, now())",
                (rc.pk, self.rid, taken, self.insp1.pk))
        nxt = self.raise_on(self.rid, self.insp1, self.dev1, area="Lairage")
        self.assertEqual(PATTERN.match(nxt).group(4), "003")

    def test_the_number_date_is_the_record_date_not_the_phone_clock(self):
        # a phone whose clock is a day behind: its time is corrected, and the number still carries the record's date
        behind = now_sa() - datetime.timedelta(days=1)
        n = self.raise_on(self.rid, self.insp1, self.dev1, entered=behind, device_time=behind)
        self.assertEqual(PATTERN.match(n).group(1), self.today.strftime("%y%m%d"))
        # a day record of yesterday (an offline day that reached the server today): yesterday's date
        y = self.today - datetime.timedelta(days=1)
        rec = DailyRecord.objects.create(record_id=uuid.UUID(record_id_for(self.ab_a, y)), abattoir=self.ab_a, record_date=y, shift="Shift 1",
                                         form_version=self.v1, opened_by=self.insp1)
        n2 = self.raise_on(str(rec.pk), self.insp1, self.dev1)
        self.assertEqual(PATTERN.match(n2).group(1), y.strftime("%y%m%d"))
        self.assertEqual(PATTERN.match(n2).group(4), "001")                # its own counter (abattoir + that date)

    def test_after_999_the_number_has_4_digits_and_at_most_21_characters(self):
        self.raise_on(self.rid, self.insp1, self.dev1)
        raw_sql("UPDATE ledger_carcounter SET last_no = 999 WHERE abattoir_id = %s", [self.ab_a.abattoir_id])
        n = self.raise_on(self.rid, self.insp1, self.dev1)
        self.assertEqual(PATTERN.match(n).group(4), "1000")
        self.assertEqual(len(n), 21)


class A2DatabaseTests(A2Case):
    def test_car_ref_is_unique_system_wide(self):
        a = self.raise_on(self.rid, self.insp1, self.dev1)
        ridc = self.open(self.ab_c, self.insp3, self.dev3, "Shift 1")
        rc = MessageReceipt.objects.create(message_id=uuid.uuid4(), device=self.dev3, person=self.insp3, msg_type="test.sql",
                                           record_id=ridc, content_hash="x", outcome="accepted", result={})
        nid = uuid.uuid4()
        raw_sql("INSERT INTO ledger_nonconformance (nc_id, message_id, record_id, car_number, area, category, level, description,"
                " immediate_action, raised_by_id, raised_at) VALUES (%s, %s, %s, %s, 'Lairage', 'c', 'Minor', 'd', NULL, %s, now())",
                (nid, rc.pk, ridc, a, self.insp3.pk))                  # the built table allows it on another record
        with self.assertRaises(IntegrityError):
            raw_sql("INSERT INTO ledger_ncdetail (nc_id, record_id, car_ref, clause, recipient_type, recipient, date_flags, flags, recorded_at)"
                    " VALUES (%s, %s, %s, '', 'abattoir', '', '[]', '[]', now())", (nid, ridc, a))

    def test_a_prefix_never_changes_and_a_counter_is_never_deleted(self):
        self.raise_on(self.rid, self.insp1, self.dev1)
        for sql in ("UPDATE ledger_carprefix SET prefix = 'ZZ'", "DELETE FROM ledger_carprefix", "DELETE FROM ledger_carcounter"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                raw_sql(sql + f" WHERE abattoir_id = '{self.ab_a.abattoir_id}'")
        self.assertEqual((CarPrefix.objects.filter(abattoir=self.ab_a).count(), CarCounter.objects.filter(abattoir=self.ab_a).count()), (1, 1))

    def test_an_nc_raise_takes_the_abattoir_date_lock_before_the_record_lock(self):
        """Brief 12 rule 9: the sync program names the abattoir + date lock first for an nc.raise, nothing for other messages."""
        m = msg("nc.raise", self.rid, {})
        self.assertEqual(_locks_before_record(m), [f"car:{self.ab_a.abattoir_id}:{self.today.isoformat()}"])
        self.assertEqual(_locks_before_record(msg("entry.set", self.rid, {})), [])


class A2ConcurrentTests(TestCase):
    """CP1: two shifts raising at the same instant, on TWO database connections. The number function holds the abattoir + date lock, so
    the second waits for the first and takes the next number. Runs on its own connections with an invented abattoir number that exists
    nowhere else (the set-up tables carry no database foreign key on purpose), so no other test sees its rows."""

    def _conn(self):
        s = connection.settings_dict
        return psycopg.connect(dbname=s["NAME"], user=s["USER"], password=s["PASSWORD"], host=s["HOST"] or None, port=s["PORT"] or None)

    def test_two_raises_at_the_same_instant_both_succeed_with_different_numbers(self):
        ab, d = uuid.uuid4(), datetime.date(2027, 1, 4)
        c1, c2 = self._conn(), self._conn()
        try:
            n1 = c1.execute("SELECT imi_car_number(%s, %s, 'SF')", (ab, d)).fetchone()[0]       # c1 holds the lock (its transaction is open)
            out = {}

            def second():
                out["n2"] = c2.execute("SELECT imi_car_number(%s, %s, 'SF')", (ab, d)).fetchone()[0]
                c2.commit()
            t = threading.Thread(target=second)
            t.start()
            time.sleep(0.5)
            self.assertTrue(t.is_alive(), "the second raise must wait for the first one's lock")
            c1.commit()
            t.join(10)
            self.assertFalse(t.is_alive())
            self.assertEqual(n1[-3:], "001")
            self.assertEqual(out["n2"][-3:], "002")
            self.assertEqual(n1[:-3], out["n2"][:-3])
        finally:
            c1.close()
            c2.close()
