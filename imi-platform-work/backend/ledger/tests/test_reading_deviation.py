"""Louis, 14 Nov 2026 (clarifying who sets the number of sterilizer and hand-wash readings): the number follows the facility's own
internal controls; FSA is the regulatory control and conforms to them; "if there are deviations the frequency of the inspections can
increase". The app FLAGS a deviation and alerts the regional manager; it NEVER changes the inspection frequency or the number itself.

A deviation: a Morning RECORDED (a decision) or CLOSED with fewer complete readings than the day's pinned site number (rule
short_readings, both rule copies, shared vectors). Today a MAY and a close both need a complete Morning, so in practice it is a stop
("may NOT commence") recorded on a Morning with too few readings. The deviation is one append-only, chained row, written in the SAME
transaction as its decision or close; the database makes the 'reading_deviation' alert from it in that same transaction (development
recipient: the .invalid test inbox only). A reading outside the facility's OWN limits is NOT flagged: those limits are not stored in
the system (only the form's regulatory limits are)."""
import uuid

from django.db import DatabaseError, transaction

from alerts.models import Alert, AlertDelivery
from ledger.models import DailyRecord, LedgerEvent, ReadingDeviation
from people.models import SiteItemSetting

from .helpers import now_sa, open_msg, raw_sql, record_id_for, results, sync
from .test_close_and_corrections import SIG
from .test_form_v2_days import FormV2DayCase


class DeviationCase(FormV2DayCase):
    def send(self, mtype, payload, rid=None):
        m = {"message_id": str(uuid.uuid4()), "type": mtype, "record_id": rid or self.rid, "entered_at": now_sa().isoformat(timespec="seconds"),
             "payload": payload, "form_version_id": str(DailyRecord.objects.get(pk=rid or self.rid).form_version_id)}
        return results(sync(self, self.insp1, self.dev1, [m]))[0]

    def stop(self, rid=None, reasons="Too few readings, line held (test)"):
        return self.send("decision.record", {"verdict": "not", "reasons": reasons}, rid=rid)


class ReadingDeviationTests(DeviationCase):
    def test_a_stop_with_fewer_sterilizer_readings_than_the_site_number_alerts_the_regional_manager(self):
        self.fill_v2({"pre.ster#5": {"number": "5", "value": ""}})            # 4 complete of the day's 5
        self.assertEqual(self.stop()["outcome"], "accepted")                    # a stop is never refused
        dev = ReadingDeviation.objects.get()
        self.assertEqual((str(dev.record_id), dev.cause_table), (self.rid, "ledger_decision"))
        self.assertEqual(dev.items, [{"item_key": "pre.ster", "required": 5, "complete": 4}])
        a = Alert.objects.get(alert_type="reading_deviation")
        self.assertEqual((a.cause_table, a.cause_id), ("ledger_readingdeviation", dev.deviation_id))
        self.assertIn("INV-A: Deviation: fewer sterilizer or hand-wash readings than the abattoir's own number", a.summary)
        self.assertEqual(list(AlertDelivery.objects.filter(alert=a).values_list("recipient_address", flat=True)), ["alerts@imi-dev.invalid"])
        self.assertTrue(Alert.objects.filter(alert_type="may_not_commence").exists())           # the stop's own alert as before
        self.assertTrue(LedgerEvent.objects.filter(record_id=self.rid, event_type="reading_deviation", ref_id=dev.deviation_id).exists())

    def test_the_site_number_counts_and_the_app_changes_neither_the_number_nor_anything_else(self):
        self.client.force_login(self.rm.user)
        r = self.client.post("/api/v1/manager/site-settings/set", {"abattoir_id": str(self.ab_a.abattoir_id), "item_key": "pre.hw",
                             "required_readings": 3, "reason": "Small abattoir (test)", "source_document": "QMS SOP-HYG-007 v3 (invented)"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        rid = record_id_for(self.ab_a, now_sa().date(), "Shift dev")
        results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift dev", form_version=self.v2.pk)]))
        self.rid = rid
        self.fill_v2({"pre.hw#3": {"number": "3", "value": ""}, "pre.hw#4": {"number": "", "value": ""}, "pre.hw#5": {"number": "", "value": ""}})
        self.assertEqual(self.stop()["outcome"], "accepted")
        self.assertEqual(ReadingDeviation.objects.get().items, [{"item_key": "pre.hw", "required": 3, "complete": 2}])
        self.assertEqual(SiteItemSetting.objects.count(), 1)                    # no number raised or changed by the app
        self.assertEqual(self.state()["settings_snapshot"], {"pre.ster": 5, "pre.hw": 3})

    def test_no_deviation_when_the_readings_are_there_a_not_ok_reading_counts_and_a_v1_day_has_no_site_number(self):
        self.fill_v2({"pre.ster#2": {"number": "2", "value": "80"}})            # NOT OK, but a complete reading
        self.assertEqual(self.stop()["outcome"], "accepted")
        st = self.state()
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": st["facts_hash"]})["outcome"], "accepted")
        r = self.send("decision.record", {"verdict": "not", "reasons": "v1 day: 1 sterilizer reading only (test)"}, rid=self.v1_rid)
        self.assertEqual(r["outcome"], "accepted")                              # v1: no snapshot, no site number
        self.assertEqual(ReadingDeviation.objects.count(), 0)
        self.assertFalse(Alert.objects.filter(alert_type="reading_deviation").exists())

    def test_the_state_the_manager_list_and_the_alerts_list_show_it(self):
        self.fill_v2({"pre.ster#5": {"number": "5", "value": ""}})
        self.stop()
        st = self.state()
        self.assertEqual(st["deviations"][0]["items"], [{"item_key": "pre.ster", "required": 5, "complete": 4}])
        self.assertEqual(st["deviations"][0]["text"], "Sterilizer: 4 complete readings, the abattoir's number is 5")
        self.client.force_login(self.rm.user)
        row = next(r for r in self.client.get("/api/v1/manager/today").json()["records"] if r["record_id"] == self.rid)
        self.assertEqual(row["deviations"], ["Sterilizer: 4 complete readings, the abattoir's number is 5"])
        al = self.client.get("/api/v1/manager/alerts").json()["alerts"]
        self.assertIn("reading_deviation", [a["alert_type"] for a in al])

    def test_the_database_guards_the_deviation_row(self):
        self.fill_v2({"pre.ster#5": {"number": "5", "value": ""}})
        self.stop()
        dev = ReadingDeviation.objects.get()
        with self.assertRaisesRegex(DatabaseError, "append-only"):
            raw_sql("UPDATE ledger_readingdeviation SET items = '[]'::jsonb")
        with self.assertRaisesRegex(DatabaseError, "append-only"):
            raw_sql("DELETE FROM ledger_readingdeviation")
        did = Alert.objects.get(alert_type="may_not_commence").cause_id
        bad = [
            ('[{"item_key": "pre.ster", "required": 4, "complete": 3}]', did, self.rid),      # not the day's number
            ('[{"item_key": "pre.ster", "required": 5, "complete": 5}]', did, self.rid),      # not short
            ('[]', did, self.rid),                                                           # nothing
            ('[{"item_key": "pre.ster", "required": 5, "complete": 4}]', uuid.uuid4(), self.rid),   # no such cause
            ('[{"item_key": "pre.ster", "required": 2, "complete": 1}]', did, self.v1_rid),   # a v1 day: no snapshot (and not its decision)
            ('[{"item_key": "pre.floor", "required": 5, "complete": 4}]', did, self.rid),     # not a site number
        ]
        for items, cid, rid in bad:
            with self.subTest(items=items, rid=rid), self.assertRaises(DatabaseError), transaction.atomic():
                raw_sql("INSERT INTO ledger_readingdeviation (deviation_id, record_id, cause_table, cause_id, items, created_at)"
                        " VALUES (gen_random_uuid(), %s, 'ledger_decision', %s, %s::jsonb, now())", (rid, str(cid), items))
        self.assertEqual(ReadingDeviation.objects.count(), 1)
        self.assertEqual(Alert.objects.filter(alert_type="reading_deviation").count(), 1)
        self.assertEqual(str(dev.cause_id), str(did))
