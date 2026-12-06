"""Item 5: the ledger. Day record, message receipts, entries, readings, the chain, append-only guards, day.open,
entry.set, POST /sync (a message is kept ONCE however often it arrives), verify_chain."""
import datetime
import random
import uuid
from decimal import Decimal

from django.db import DatabaseError, IntegrityError
from django.test import TestCase

from formdefs.loader import load_form_file, publish
from ledger.models import DailyRecord, Entry, LedgerEvent, MessageReceipt, Reading
from ledger.state import current_values

from .helpers import (V1_FILE, body, entry_msg, full_morning_msgs, make_world, msg, now_sa, open_msg, raw_sql, record_id_for,
                      results, sync)


class OpenDayTests(TestCase):
    def setUp(self):
        make_world(self)

    def test_day_open_makes_one_record_pinned_to_the_form_version(self):
        r = results(sync(self, self.insp1, self.dev1, [open_msg(self)]))[0]
        self.assertEqual(r["outcome"], "accepted", r)
        rec = DailyRecord.objects.get()
        self.assertEqual(str(rec.record_id), record_id_for(self.ab_a, now_sa().date()))
        self.assertEqual(rec.form_version_id, self.v1.pk)
        self.assertEqual(r["record_state"]["form_version_id"], str(self.v1.pk))

    def test_second_phone_joins_the_same_day(self):
        """R19: two phones open the same abattoir, date and shift: ONE record."""
        results(sync(self, self.insp1, self.dev1, [open_msg(self)]))
        r = results(sync(self, self.insp2, self.dev2, [open_msg(self)]))[0]
        self.assertEqual(r["outcome"], "accepted")
        self.assertTrue(r.get("joined"))
        self.assertEqual(DailyRecord.objects.count(), 1)

    def test_another_shift_is_another_record(self):
        results(sync(self, self.insp1, self.dev1, [open_msg(self), open_msg(self, shift="Shift 2")]))
        self.assertEqual(DailyRecord.objects.count(), 2)

    def test_record_number_must_be_the_agreed_uuid5(self):
        m = open_msg(self)
        m["record_id"] = str(uuid.uuid4())
        r = results(sync(self, self.insp1, self.dev1, [m]))[0]
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "record_id_mismatch"))
        self.assertEqual(DailyRecord.objects.count(), 0)

    def test_another_abattoir_is_refused(self):
        r = results(sync(self, self.insp1, self.dev1, [open_msg(self, abattoir=self.ab_c)]))[0]
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "wrong_abattoir"))

    def test_a_draft_form_version_is_not_accepted(self):
        d = __import__("json").loads(V1_FILE.read_text())
        d["version_no"] = 2
        v2 = load_form_file(d)
        r = results(sync(self, self.insp1, self.dev1, [open_msg(self, form_version=v2.pk)]))[0]
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "form_version_not_accepted"))

    def test_a_date_that_is_not_today_in_south_africa_is_refused(self):
        r = results(sync(self, self.insp1, self.dev1, [open_msg(self, date=now_sa().date() - datetime.timedelta(days=3))]))[0]
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "wrong_date"))


class EntryTests(TestCase):
    def setUp(self):
        make_world(self)
        self.rid = record_id_for(self.ab_a, now_sa().date())
        results(sync(self, self.insp1, self.dev1, [open_msg(self)]))

    def put(self, item, slot, value, **kw):
        return results(sync(self, self.insp1, self.dev1, [entry_msg(self, self.rid, item, slot, value, **kw)]))[0]

    def test_an_answer_is_accepted_and_numbered_in_the_chain(self):
        a = self.put("pre.floor", 1, {"answer": "yes"})
        b = self.put("pre.soap", 1, {"answer": "yes"})
        self.assertEqual((a["outcome"], b["outcome"]), ("accepted", "accepted"))
        self.assertEqual(b["chain_seq"], a["chain_seq"] + 1)
        self.assertIn("received_at", a)

    def test_a_reading_is_judged_by_the_server_and_never_rounded(self):
        """R1, D7 (Louis, 13 Nov 2026): at most 2 decimals. 7.004 cannot be typed (3 decimals); 7.01 is stored exactly and is OUT; 7 is OK (phone L485)."""
        self.put("pre.chiller.product", 1, {"answer": "Fresh"})
        r = self.put("pre.chiller.temp", 1, {"value": "7.01", "phone_result": "ok"})
        self.assertEqual(r["server_result"]["result"], "out")
        rd = Reading.objects.get(entry__entry_id=r["entry_id"])
        self.assertEqual(rd.value_num, Decimal("7.01"))
        self.assertEqual(rd.phone_result, "ok")          # what the phone said is kept; the server's result stands
        self.assertEqual(rd.result, "out")
        self.assertEqual(self.put("pre.chiller.temp", 1, {"value": "7"})["server_result"]["result"], "ok")
        for typed in ("7.00004", "7.0001", "7.004", "7.000"):
            bad = self.put("pre.chiller.temp", 1, {"value": typed})
            self.assertEqual((bad["outcome"], bad["reason_code"]), ("rejected", "too_many_decimals"), typed)

    def test_a_temperature_before_fresh_or_frozen_is_stored_but_not_judged(self):
        """R2: stored as typed; no reading row until Fresh or Frozen is known."""
        r = self.put("pre.chiller.temp", 2, {"value": "5"})
        self.assertEqual(r["outcome"], "accepted")
        self.assertIsNone(r.get("server_result"))
        self.assertFalse(Reading.objects.filter(entry__entry_id=r["entry_id"]).exists())

    def test_sterilizer_reading_with_its_number(self):
        r = self.put("pre.ster", 1, {"number": "3", "value": "81.99"})
        self.assertEqual(r["server_result"], {"result": "out", "limit": 82, "direction": "min", "unit": "°C"})

    def test_not_a_number_and_unknown_items_are_refused_and_kept_as_receipts(self):
        r1 = self.put("pre.ster", 1, {"number": "3", "value": "warm"})
        r2 = self.put("pre.nonsense", 1, {"answer": "yes"})
        r3 = self.put("pre.floor", 1, {"answer": "maybe"})
        r4 = self.put("pre.chiller.clean", 3, {"answer": "yes"})      # abattoir A has 2 chillers
        self.assertEqual([r1["reason_code"], r2["reason_code"], r3["reason_code"], r4["reason_code"]],
                         ["not_a_number", "unknown_item", "bad_answer", "bad_slot"])
        self.assertEqual(MessageReceipt.objects.filter(outcome="rejected").count(), 4)
        self.assertEqual(Entry.objects.count(), 0)

    def test_entry_for_a_day_that_was_never_opened(self):
        other = record_id_for(self.ab_a, now_sa().date(), "Shift 9")
        r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, other, "pre.floor", 1, {"answer": "yes"})]))[0]
        self.assertEqual(r["reason_code"], "dependency_unknown")

    def test_current_value_is_the_latest_line_and_old_lines_stay(self):
        self.put("pre.floor", 1, {"answer": "no"})
        self.put("pre.floor", 1, {"answer": "yes"})
        rec = DailyRecord.objects.get()
        self.assertEqual(current_values(rec)["pre.floor#1"], {"answer": "yes"})
        self.assertEqual(Entry.objects.filter(item_key="pre.floor").count(), 2)

    def test_a_cleared_value_is_gone_from_the_current_values(self):
        self.put("am.lot", 2, {"lot": "Lot 2", "insp": "1", "fit": "1"})
        self.put("am.lot", 2, {"clear": True})
        self.assertNotIn("am.lot#2", current_values(DailyRecord.objects.get()))

    def test_a_whole_morning_can_be_entered(self):
        rs = results(sync(self, self.insp1, self.dev1, full_morning_msgs(self, self.rid)))
        self.assertTrue(all(r["outcome"] == "accepted" for r in rs), [r for r in rs if r["outcome"] != "accepted"])
        st = self.client.get(f"/api/v1/records/{self.rid}/state").json()
        self.assertEqual((st["missing"], st["am_missing"], st["fails"]), ([], [], []))


class IdempotencyTests(TestCase):
    def setUp(self):
        make_world(self)
        self.rid = record_id_for(self.ab_a, now_sa().date())
        results(sync(self, self.insp1, self.dev1, [open_msg(self)]))

    def test_the_same_message_twice_is_one_entry_with_the_same_answer(self):
        """Dropped connection case 2: stored, but the answer was lost; the phone sends again (phone L541 L552)."""
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        a = results(sync(self, self.insp1, self.dev1, [m]))[0]
        b = results(sync(self, self.insp1, self.dev1, [m]))[0]
        self.assertFalse(a["duplicate"])
        self.assertTrue(b["duplicate"])
        self.assertEqual((a["chain_seq"], a["entry_id"], a["received_at"]), (b["chain_seq"], b["entry_id"], b["received_at"]))
        self.assertEqual(Entry.objects.count(), 1)

    def test_the_same_number_with_other_content_is_refused(self):
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        results(sync(self, self.insp1, self.dev1, [m]))
        m2 = dict(m, payload={"item_key": "pre.floor", "slot": 1, "answer": "no"})
        r = results(sync(self, self.insp1, self.dev1, [m2]))[0]
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "message_id_reused"))
        self.assertEqual(Entry.objects.get().answer, "yes")

    def test_200_messages_sent_twice_in_random_order_give_200_entries(self):
        """Design test suite 4: 200 messages made offline, sent twice, random order, batches of 20."""
        msgs = []
        for i in range(200):
            msgs.append(entry_msg(self, self.rid, "pre.ster", 1 + (i % 20), {"number": str(i), "value": str(80 + i % 5)}))
        sent = msgs + msgs
        random.Random(12).shuffle(sent)
        dup = 0
        for i in range(0, len(sent), 20):
            for r in results(sync(self, self.insp1, self.dev1, sent[i:i + 20])):
                self.assertEqual(r["outcome"], "accepted")
                dup += r["duplicate"]
        self.assertEqual(Entry.objects.count(), 200)
        self.assertEqual(MessageReceipt.objects.filter(msg_type="entry.set").count(), 200)
        self.assertEqual(dup, 200)
        self.assertEqual(LedgerEvent.objects.filter(record_id=self.rid).count(), 200)
        self.assertEqual(sorted(LedgerEvent.objects.filter(record_id=self.rid).values_list("chain_seq", flat=True)), list(range(1, 201)))


class CallShapeTests(TestCase):
    def setUp(self):
        make_world(self)
        self.client.force_login(self.insp1.user)

    def post(self, data):
        return self.client.post("/api/v1/sync", data, content_type="application/json")

    def test_malformed_calls_are_422_and_store_nothing(self):
        good = body(self.dev1, [open_msg(self)])
        for bad in ({}, {**good, "extra": 1}, {**good, "messages": "x"}, {**good, "messages": [{**good["messages"][0], "surprise": 1}]},
                    {**good, "messages": [{**good["messages"][0], "message_id": "not-a-uuid"}]}, {**good, "device_time": "yesterday"}):
            self.assertEqual(self.post(bad).status_code, 422, bad)
        self.assertEqual(MessageReceipt.objects.count(), 0)

    def test_more_than_20_messages_is_413(self):
        self.assertEqual(self.post(body(self.dev1, [open_msg(self)] * 21)).status_code, 413)

    def test_someone_elses_phone_is_refused(self):
        self.assertEqual(self.post(body(self.dev2, [open_msg(self)])).status_code, 403)

    def test_a_revoked_phone_is_refused(self):
        from django.utils import timezone
        self.dev1.revoked_at = timezone.now()
        self.dev1.save()
        self.assertEqual(self.post(body(self.dev1, [open_msg(self)])).status_code, 403)

    def test_a_manager_cannot_send_morning_messages(self):
        self.client.force_login(self.rm.user)
        self.assertEqual(self.post(body(self.dev1, [open_msg(self)])).status_code, 403)

    def test_signed_out_is_refused(self):
        self.client.logout()
        self.assertIn(self.post(body(self.dev1, [open_msg(self)])).status_code, (401, 403))


class AppendOnlyAndChainTests(TestCase):
    def setUp(self):
        make_world(self)
        self.rid = record_id_for(self.ab_a, now_sa().date())
        results(sync(self, self.insp1, self.dev1, [open_msg(self)]))
        results(sync(self, self.insp1, self.dev1, full_morning_msgs(self, self.rid)))

    def test_ledger_lines_cannot_be_changed_or_removed_even_by_the_table_owner(self):
        for table in ("ledger_entry", "ledger_reading", "ledger_messagereceipt", "ledger_ledgerevent", "ledger_dailyrecord"):
            for sql in (f"UPDATE {table} SET record_id = record_id", f"DELETE FROM {table}", f"TRUNCATE {table} CASCADE"):
                if table == "ledger_reading":
                    sql = sql.replace("record_id = record_id", "unit = unit")
                if table == "ledger_messagereceipt":
                    sql = sql.replace("record_id = record_id", "msg_type = msg_type")
                with self.subTest(sql=sql), self.assertRaisesRegex(DatabaseError, "append-only"):
                    raw_sql("SET CONSTRAINTS ALL IMMEDIATE; " + sql)

    def test_the_database_refuses_a_reading_stored_ok_on_the_wrong_side(self):
        """R1 in the database: the CHECK ties the stored result to the raw number."""
        e = Entry.objects.filter(item_key="pre.ster").first()
        with self.assertRaises(IntegrityError):
            raw_sql("INSERT INTO ledger_reading (entry_id, form_item_id, value_num, direction, limit_num, unit, result, rule_version)"
                    " SELECT gen_random_uuid(), form_item_id, 81.9999, 'min', 82, '°C', 'ok', 'x' FROM formdefs_formitem LIMIT 1")
        self.assertIsNotNone(e)

    def test_the_value_column_does_not_round(self):
        rows = raw_sql("SELECT format_type(atttypid, atttypmod) FROM pg_attribute WHERE attrelid = 'ledger_reading'::regclass AND attname = 'value_num'")
        self.assertEqual(rows[0][0], "numeric")

    def test_verify_chain_passes_on_an_untouched_record(self):
        self.assertEqual(raw_sql("SELECT * FROM imi_verify_chain(%s)", (self.rid,)), [])

    def test_verify_chain_names_a_line_changed_behind_the_triggers(self):
        """The backup drill check: an administrator who switches the guard off and edits a line is caught."""
        raw_sql("SET CONSTRAINTS ALL IMMEDIATE; ALTER TABLE ledger_entry DISABLE TRIGGER USER; UPDATE ledger_entry SET answer = 'no' WHERE item_key = 'pre.floor';"
                " ALTER TABLE ledger_entry ENABLE TRIGGER USER;")
        bad = raw_sql("SELECT * FROM imi_verify_chain(%s)", (self.rid,))
        self.assertEqual(len(bad), 1)
        seq = bad[0][0]
        self.assertEqual(LedgerEvent.objects.get(record_id=self.rid, chain_seq=seq).ref_id, Entry.objects.get(item_key="pre.floor").entry_id)

    def test_verify_chain_names_a_removed_line(self):
        raw_sql("SET CONSTRAINTS ALL IMMEDIATE; ALTER TABLE ledger_ledgerevent DISABLE TRIGGER USER;")
        raw_sql("DELETE FROM ledger_ledgerevent WHERE record_id = %s AND chain_seq = 5", (self.rid,))
        raw_sql("ALTER TABLE ledger_ledgerevent ENABLE TRIGGER USER;")
        self.assertFalse(LedgerEvent.objects.filter(record_id=self.rid, chain_seq=5).exists())
        bad = raw_sql("SELECT * FROM imi_verify_chain(%s)", (self.rid,))
        self.assertEqual((bad[0][0], bad[0][1]), (5, "line missing"))


class SwapPinTests(TestCase):
    """Design test suite 9, second half: a day opened on version 1 stays on version 1 after version 2 is published."""

    def setUp(self):
        make_world(self)

    def test_a_day_stays_on_its_version_and_a_new_day_uses_the_new_one(self):
        today = now_sa().date()
        rid1 = record_id_for(self.ab_a, today, "Shift 1")
        results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift 1")]))
        d = __import__("json").loads(V1_FILE.read_text())
        d["version_no"] = 2
        d["placeholder"] = False
        d["source_document"] = "Invented test version 2"
        for it in d["items"]:
            if it["item_key"] == "pre.ster":
                it["limit_num"] = 85
        v2 = publish(load_form_file(d))
        # the v1 day still judges 83 against 82 (OK)
        r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, rid1, "pre.ster", 1, {"number": "1", "value": "83"})]))[0]
        self.assertEqual(r["server_result"]["result"], "ok")
        # a message for the v1 day carrying v2 is refused and told the pinned version
        r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, rid1, "pre.ster", 1, {"number": "1", "value": "83"}, form_version=v2.pk)]))[0]
        self.assertEqual(r["reason_code"], "form_version_not_accepted")
        self.assertEqual(r["record_state"]["form_version_id"], str(self.v1.pk))
        # a new day opens on v2 and judges 83 against 85 (OUT)
        rid2 = record_id_for(self.ab_a, today, "Shift 2")
        results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift 2", form_version=v2.pk)]))
        r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, rid2, "pre.ster", 1, {"number": "1", "value": "83"}, form_version=v2.pk)]))[0]
        self.assertEqual(r["server_result"], {"result": "out", "limit": 85, "direction": "min", "unit": "°C"})
        self.assertEqual(DailyRecord.objects.get(record_id=rid1).form_version_id, self.v1.pk)
        self.assertEqual(DailyRecord.objects.get(record_id=rid2).form_version_id, v2.pk)
