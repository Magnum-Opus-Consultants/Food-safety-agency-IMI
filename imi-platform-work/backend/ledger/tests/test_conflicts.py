"""Item 13: "first change wins" (design 5.2; Louis, 12 Nov 2026: first to ARRIVE, only the regional manager settles).

A message names the ledger number its phone had seen (base_chain_seq). If the item changed after that, by ANOTHER person,
the later message is stored (nothing is lost) but HELD, and a conflict case opens for the regional manager, who applies
it or keeps the current value; both ways write a history line. A person changing their own entry is never a conflict."""
from django.db import DatabaseError
from django.test import TestCase

from ledger.models import ConflictCase, ConflictSettlement, DailyRecord, Entry, HistoryEntry, LedgerEvent
from ledger.state import current_values

from .helpers import entry_msg, raw_sql, results, sync
from .test_decisions import MorningCase


class ConflictTests(MorningCase):
    def setUp(self):
        super().setUp()
        self.seen = self.state()["last_chain_seq"]                    # what both phones have seen
        self.first = self.put("pre.floor", 1, {"answer": "no"})        # inspector 1's change arrives first

    def by2(self, value, base):
        return results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "pre.floor", 1, value, base=base)]))[0]

    def values(self):
        return current_values(DailyRecord.objects.get(pk=self.rid))

    def test_the_second_change_by_another_person_is_held_not_lost(self):
        r = self.by2({"answer": "yes"}, base=self.seen)
        self.assertEqual(r["outcome"], "held")
        self.assertEqual(Entry.objects.get(pk=r["entry_id"]).status, "held")
        self.assertEqual(self.values()["pre.floor#1"], {"answer": "no"})          # first change wins
        case = ConflictCase.objects.get()
        self.assertEqual((str(case.held_entry_id), str(case.current_entry_id)), (r["entry_id"], self.first["entry_id"]))
        self.assertEqual(r["case_id"], str(case.case_id))

    def test_a_person_changing_their_own_entry_is_never_a_conflict(self):
        r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"}, base=self.seen)]))[0]
        self.assertEqual(r["outcome"], "accepted")
        self.assertEqual(ConflictCase.objects.count(), 0)

    def test_a_phone_that_had_seen_the_change_is_not_a_conflict(self):
        self.assertEqual(self.by2({"answer": "yes"}, base=self.first["chain_seq"])["outcome"], "accepted")
        self.assertEqual(self.values()["pre.floor#1"], {"answer": "yes"})

    def test_another_item_is_not_a_conflict(self):
        r = results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "pre.soap", 1, {"answer": "no"}, base=self.seen)]))[0]
        self.assertEqual(r["outcome"], "accepted")

    def settle(self, who, case_id, outcome, note="Checked with both inspectors (test)"):
        self.client.force_login(who.user)
        return self.client.post(f"/api/v1/manager/conflicts/{case_id}/settle", {"outcome": outcome, "note": note}, content_type="application/json")

    def test_the_regional_manager_applies_the_held_change(self):
        case = self.by2({"answer": "yes"}, base=self.seen)["case_id"]
        self.client.force_login(self.rm.user)
        listed = self.client.get("/api/v1/manager/conflicts").json()["conflicts"]
        self.assertEqual([c["case_id"] for c in listed], [case])
        self.assertEqual((listed[0]["held"]["value"], listed[0]["current"]["value"]), ({"answer": "yes"}, {"answer": "no"}))
        r = self.settle(self.rm, case, "apply_held")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.values()["pre.floor#1"], {"answer": "yes"})
        h = HistoryEntry.objects.get()
        self.assertEqual((h.route, h.changed_by_id, h.reason), ("conflict_settled", self.rm.pk, "Checked with both inspectors (test)"))
        self.assertEqual(Entry.objects.get(pk=h.old_entry_id).answer, "no")
        self.assertEqual(Entry.objects.get(pk=h.new_entry_id).answer, "yes")
        self.assertTrue(LedgerEvent.objects.filter(record_id=self.rid, event_type="conflict_settlement").exists())
        self.assertEqual(self.client.get("/api/v1/manager/conflicts").json()["conflicts"], [])
        self.assertEqual(raw_sql("SELECT * FROM imi_verify_chain(%s)", (self.rid,)), [])

    def test_the_regional_manager_keeps_the_current_value(self):
        case = self.by2({"answer": "yes"}, base=self.seen)["case_id"]
        self.assertEqual(self.settle(self.rm, case, "keep_current").status_code, 200)
        self.assertEqual(self.values()["pre.floor#1"], {"answer": "no"})
        self.assertEqual(HistoryEntry.objects.get().route, "conflict_settled")

    def test_only_the_regional_manager_in_scope_settles_and_only_once(self):
        case = self.by2({"answer": "yes"}, base=self.seen)["case_id"]
        for who in (self.arm, self.insp1, self.insp2, self.imi, self.rm_s):
            self.assertIn(self.settle(who, case, "apply_held").status_code, (403, 404), who.login_name)
        self.assertEqual(self.settle(self.rm, case, "apply_held").status_code, 200)
        self.assertEqual(self.settle(self.rm, case, "keep_current").status_code, 409)
        self.assertEqual(self.settle(self.rm, case, "maybe").status_code, 422)

    def test_the_database_refuses_a_settlement_by_someone_who_is_not_a_regional_manager(self):
        case = self.by2({"answer": "yes"}, base=self.seen)["case_id"]
        with self.assertRaisesRegex(DatabaseError, "regional manager"):
            raw_sql("INSERT INTO ledger_conflictsettlement (case_id, record_id, outcome, settled_by_id, settled_at, note) VALUES (%s, %s, 'keep_current', %s, now(), 'x')",
                    (case, self.rid, self.arm.pk))
        self.assertEqual(ConflictSettlement.objects.count(), 0)

    def test_held_values_do_not_count_for_the_decision(self):
        self.by2({"answer": "yes"}, base=self.seen)
        st = self.state()
        self.assertIn("Slaughter floor: all equipment clean: No", st["fails"])
        self.assertEqual(st["held_count"], 1)

    def test_conflicts_and_history_are_append_only(self):
        case = self.by2({"answer": "yes"}, base=self.seen)["case_id"]
        self.settle(self.rm, case, "apply_held")
        for t in ("ledger_conflictcase", "ledger_conflictsettlement", "ledger_historyentry"):
            with self.subTest(t=t), self.assertRaisesRegex(DatabaseError, "append-only"):
                raw_sql(f"DELETE FROM {t}")
