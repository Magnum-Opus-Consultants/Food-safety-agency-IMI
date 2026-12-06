"""Review finding F-S5 (13 Nov 2026): a row with no ledger line was not noticed by the chain check. Written before the fix; failed."""

from ledger.models import DailyRecord
from ledger.state import current_values

from .helpers import raw_sql
from .test_decisions import MorningCase


class OffLedgerRowTests(MorningCase):
    """F-S5. Somebody who can switch the chain trigger off can put a row into a chained table WITHOUT a ledger line. The
    program then reads it as the newest answer (it has no ledger number, so it sorts last). The chain check must name it."""

    def smuggle(self):
        raw_sql("SET CONSTRAINTS ALL IMMEDIATE; ALTER TABLE ledger_entry DISABLE TRIGGER chain;")
        raw_sql("INSERT INTO ledger_entry (entry_id, message_id, record_id, part, item_key, slot, answer, author_id, entered_at, status)"
                " VALUES (gen_random_uuid(), %s, %s, 'morning', 'pre.floor', 1, 'no', %s, now(), 'applied')",
                (self.receipt().pk, self.rid, self.insp1.pk))
        raw_sql("ALTER TABLE ledger_entry ENABLE TRIGGER chain;")

    def test_verify_chain_names_a_row_that_has_no_ledger_line(self):
        self.assertEqual(raw_sql("SELECT * FROM imi_verify_chain(%s)", (self.rid,)), [])
        self.smuggle()
        self.assertEqual(current_values(DailyRecord.objects.get(pk=self.rid))["pre.floor#1"], {"answer": "no"})   # it IS read as current
        bad = raw_sql("SELECT * FROM imi_verify_chain(%s)", (self.rid,))
        self.assertEqual(len(bad), 1, bad)
        self.assertIn("no ledger line", bad[0][1])
        self.assertIn("ledger_entry", bad[0][1])

    def test_the_ledger_view_shows_the_failed_check(self):
        self.smuggle()
        self.client.force_login(self.rm.user)
        chk = self.client.get(f"/api/v1/records/{self.rid}/ledger").json()["chain_check"]
        self.assertFalse(chk["ok"])
        self.assertIn("no ledger line", chk["problem"])
