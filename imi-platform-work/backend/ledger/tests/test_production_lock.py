"""Item 8: "Slaughter may NOT commence" is an INSTRUCTION (Louis, 12 Nov 2026). While the latest decision is NOT,
every Production capture message is refused, by the program AND by the database. No message type unlocks it (no
escape hatch). With no decision yet, Production is accepted with a WARNING, never a block (R14)."""
import re
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError
from django.test import TestCase

from ledger.models import Entry
from ledger.production import PROBE_KEYS
from ledger.sync import HANDLERS

from .helpers import prod_msg, raw_sql, results, sync
from .test_decisions import MorningCase


class ProductionLockTests(MorningCase):
    def probe(self, key="prod.count", data="valid"):
        """A Production capture message. Since the Production build (spec 29 Nov 2026) its payload is {"item_key", "slot", "data"} and
        the content is checked; the lock is checked FIRST, so a locked day refuses every kind whatever it carries."""
        return results(sync(self, self.insp1, self.dev1, [prod_msg(self, self.rid, key, data=data)]))[0]

    def test_with_no_decision_production_is_a_warning_not_a_block(self):
        """R14: phone L966 L968 L970 L971 L973 (count, condemnation, stun-to-bleed and 'complete' all accepted, with the warning)."""
        for key in ("prod.count", "prod.carcass_condemnation", "prod.stun_to_bleed", "prod.complete"):
            r = self.probe(key)
            self.assertEqual((r["outcome"], r["warnings"]), ("accepted", ["no_decision"]), key)

    def test_after_not_every_production_kind_is_refused(self):
        """R13: phone L570 L571 L757 L766 L767 L768 L770 L771 L799 L800 L801 (counts, condemnations, post-mortem, complete,
        stun-to-bleed, bleeding, detained, notifiable card, scheduled checks, confirm count, shift buttons)."""
        self.decide("not", "Sterilizer failed (test)")
        self.assertTrue(self.state()["instruction_active"])
        for key in sorted(PROBE_KEYS):
            with self.subTest(key=key):
                r = self.probe(key)
                self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "instruction_active"))
        self.assertEqual(Entry.objects.filter(part="production").count(), 0)

    def test_the_database_refuses_production_under_the_instruction_even_by_sql(self):
        """R13 in the database: phone L781 L783 L785 (left-over controls and direct writes change nothing)."""
        self.decide("not", "Failed (test)")
        with self.assertRaisesRegex(DatabaseError, "may NOT commence"):
            raw_sql("INSERT INTO ledger_entry (entry_id, message_id, record_id, part, item_key, slot, value_text, author_id, entered_at, status)"
                    " VALUES (gen_random_uuid(), %s, %s, 'production', 'prod.count', 1, '9', %s, now(), 'applied')",
                    (self.receipt().pk, self.rid, self.insp1.pk))

    def test_still_open_under_the_instruction(self):
        """R13: phone L765 L789 L791 (raise a non-conformance, release, the resolution, a new decision; the lock stays after a Minor)."""
        self.decide("not", "Failed (test)")
        self.assertEqual(self.nc("Minor", imm=None)["outcome"], "accepted")
        self.assertEqual(self.probe()["reason_code"], "instruction_active")
        h = self.nc("Critical")["hold_id"]
        self.assertEqual(self.release(h)["outcome"], "accepted")
        self.assertEqual(self.resolve("Fixed (test)")["outcome"], "accepted")
        self.assertEqual(self.probe()["reason_code"], "instruction_active")       # resolved is not enough: a new MAY is needed
        self.assertEqual(self.decide("may", "Fixed (test)")["outcome"], "accepted")

    def test_after_resolution_and_may_production_opens_again(self):
        """R13: phone L834 L835."""
        self.decide("not", "Failed (test)")
        self.resolve("Fixed (test)")
        self.decide("may", "Fixed (test)")
        r = self.probe()
        self.assertEqual((r["outcome"], r["warnings"]), ("accepted", []))

    def test_a_second_not_locks_again_and_the_earlier_count_stays(self):
        """R13: phone L840 L842."""
        self.decide("may")
        first = self.probe(data={"line": 1, "species": "Cattle", "head": 12})
        self.decide("not", "Failed again (test)")
        self.assertEqual(self.probe(data={"line": 1, "species": "Cattle", "head": 13})["reason_code"], "instruction_active")
        e = Entry.objects.get(part="production")
        self.assertEqual((str(e.entry_id), e.value_json["head"]), (first["entry_id"], 12))

    def test_an_out_of_date_may_warns_production(self):
        """R12/R13: phone L547 (Production warns that the morning decision is out of date)."""
        self.decide("may")
        self.put("pre.ster", 2, {"number": "2", "value": "70"})
        self.assertEqual(self.probe()["warnings"], ["decision_out_of_date"])

    def test_no_message_type_unlocks_production(self):
        """R13, Louis 12 Nov 2026 ('remove the escape hatch'): every message type the server knows is sent under the
        instruction with an 'unlock'-shaped payload; Production stays locked."""
        self.decide("not", "Failed (test)")
        for mtype in sorted(HANDLERS):
            if mtype == "day.open":
                continue
            self.send(mtype, {"unlock": True, "started_anyway": True, "override": True})
        self.assertEqual(self.probe()["reason_code"], "instruction_active")
        self.assertTrue(self.state()["instruction_active"])

    def test_no_hatch_words_in_the_server_code(self):
        """phone 12d twin, server side: no code path named like the removed hatch."""
        bad = re.compile(r"started.?anyway|escape.?hatch|override.?instruction|unlock.?production", re.I)
        for f in Path(settings.BASE_DIR).rglob("*.py"):
            if "/tests/" in str(f) or "migrations" in f.parts:
                continue
            self.assertIsNone(bad.search(f.read_text(encoding="utf-8")), str(f))

    def test_an_unknown_production_item_is_still_unknown(self):
        self.assertEqual(self.probe("prod.anything")["reason_code"], "unknown_item")
