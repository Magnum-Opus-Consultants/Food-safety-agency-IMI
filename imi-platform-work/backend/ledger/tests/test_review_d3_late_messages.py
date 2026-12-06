"""Review decision D3 (13 Nov 2026), decided on technical grounds, written before the change.

A day can be opened, filled and decided for a past date, because the design allows work to be typed offline at any time and
the server cannot tell late sending from back-filling. Those messages stay accepted. But every message whose entry time is
more than 24 hours before it ARRIVED is marked "late" for the regional manager: on the manager's today list (a count) and
on every line of the ledger view. The mark is derived by the read model from what the receipt already stores (the phone's
entry time, the measured clock difference, the arrival time); no ledger row and nothing in the hash chain is changed."""
import datetime

from django.db import connection

from ledger.models import LedgerEvent

from .helpers import SA, entry_msg, iso, msg, now_sa, open_msg, record_id_for, results, sync
from .test_decisions import MorningCase


class LateMessageTests(MorningCase):
    def send_entered(self, ago, item="pre.floor", slot=1, value=None, device_time=None, who=None, dev=None):
        m = entry_msg(self, self.rid, item, slot, value or {"answer": "yes"})
        m["entered_at"] = iso(now_sa() - ago)
        r = results(sync(self, who or self.insp1, dev or self.dev1, [m], device_time=device_time))[0]
        return m, r

    def get(self, who, url):
        self.client.force_login(who.user)
        return self.client.get(url)

    def ledger(self):
        return self.get(self.rm, f"/api/v1/records/{self.rid}/ledger").json()

    def today_row(self):
        return [r for r in self.get(self.rm, "/api/v1/manager/today").json()["records"] if r["record_id"] == self.rid][0]

    def test_a_message_entered_more_than_24_hours_before_it_arrived_is_still_accepted(self):
        m, r = self.send_entered(datetime.timedelta(hours=30))
        self.assertEqual(r["outcome"], "accepted", r)

    def test_a_late_message_is_marked_on_its_ledger_line_and_only_that_line(self):
        m, r = self.send_entered(datetime.timedelta(hours=30))
        ev = self.ledger()["events"]
        late = [e for e in ev if e.get("late")]
        self.assertEqual(len(late), 1, [e["what"] for e in late])
        self.assertIn("pre.floor", late[0]["what"])
        self.assertEqual(late[0]["late_hours"], 30)
        self.assertIn("late", late[0]["late_text"].lower())
        self.assertTrue(all("late" in e and e["late"] in (True, False) for e in ev))            # every line says so either way

    def test_the_manager_today_list_counts_the_late_messages(self):
        self.assertEqual(self.today_row()["late_count"], 0)
        self.send_entered(datetime.timedelta(hours=30))
        self.send_entered(datetime.timedelta(days=3), item="pre.soap")
        row = self.today_row()
        self.assertEqual(row["late_count"], 2)
        self.assertEqual(row["late_max_hours"], 72)

    def test_the_state_of_the_record_carries_the_count_too(self):
        self.send_entered(datetime.timedelta(hours=30))
        self.assertEqual(self.state()["late_count"], 1)

    def test_just_under_and_just_over_24_hours(self):
        self.send_entered(datetime.timedelta(hours=23, minutes=50))
        self.assertEqual(self.today_row()["late_count"], 0)
        self.send_entered(datetime.timedelta(hours=24, minutes=10), item="pre.soap")
        self.assertEqual(self.today_row()["late_count"], 1)

    def test_a_phone_whose_clock_is_days_behind_but_sends_at_once_is_not_late(self):
        """The clock rule corrects the entry time by the measured difference: a wrong clock is not lateness."""
        behind = now_sa() - datetime.timedelta(days=3)
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        m["entered_at"] = iso(behind - datetime.timedelta(minutes=2))
        r = results(sync(self, self.insp1, self.dev1, [m], device_time=behind))[0]
        self.assertEqual(r["outcome"], "accepted")
        self.assertEqual(self.today_row()["late_count"], 0)
        self.assertFalse(any(e["late"] for e in self.ledger()["events"]))

    def test_the_morning_decision_and_every_message_type_carry_the_mark(self):
        m = {"message_id": "00000000-0000-4000-8000-0000000000d3", "type": "decision.record", "record_id": self.rid, "entered_at": iso(now_sa() - datetime.timedelta(hours=40)),
             "payload": {"verdict": "may", "phone_facts_hash": self.state()["facts_hash"]}, "form_version_id": str(self.v1.pk)}
        r = results(sync(self, self.insp1, self.dev1, [m]))[0]
        self.assertEqual(r["outcome"], "accepted", r)
        late = [e for e in self.ledger()["events"] if e["late"]]
        self.assertEqual([e["event_type"] for e in late], ["decision"])

    def test_a_past_day_opened_now_is_accepted_and_counted_late(self):
        past = now_sa().date() - datetime.timedelta(days=3)
        m = open_msg(self, date=past)
        m["entered_at"] = iso(datetime.datetime.combine(past, datetime.time(9, 0), tzinfo=SA))
        r = results(sync(self, self.insp1, self.dev1, [m]))[0]
        self.assertEqual(r["outcome"], "accepted", r)
        rid = record_id_for(self.ab_a, past)
        self.client.force_login(self.rm.user)
        row = [x for x in self.client.get(f"/api/v1/manager/today?date={past.isoformat()}").json()["records"] if x["record_id"] == rid][0]
        self.assertEqual(row["late_count"], 1)

    def test_the_ledger_and_its_chain_are_untouched(self):
        self.send_entered(datetime.timedelta(hours=30))
        before = [(e.chain_seq, bytes(e.row_hash)) for e in LedgerEvent.objects.filter(record_id=self.rid).order_by("chain_seq")]
        view = self.ledger()
        self.assertTrue(view["chain_check"]["ok"])
        after = [(e.chain_seq, bytes(e.row_hash)) for e in LedgerEvent.objects.filter(record_id=self.rid).order_by("chain_seq")]
        self.assertEqual(before, after)
        with connection.cursor() as cur:
            cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name IN ('ledger_ledgerevent','ledger_entry') AND column_name ILIKE '%late%'")
            self.assertEqual(cur.fetchall(), [])                          # no new column on a ledger table
