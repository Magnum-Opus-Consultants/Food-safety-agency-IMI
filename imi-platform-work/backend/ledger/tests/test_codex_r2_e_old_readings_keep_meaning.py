"""Codex round 2, finding E (14 Nov 2026). D7 (at most 2 decimals) was put in the SAME parser the evaluation and the fingerprint use, so a
reading accepted before the change (81.999, below the 82 limit) changed meaning after the upgrade: the Morning went from complete to
incomplete, the sterilizer failure disappeared, the facts fingerprint changed and a signed decision went out of date with no change to
the inspection. Now the cap is checked only where a NEW reading is captured; what is on the ledger is read as before D7.
Written before the change; the tests of the old reading failed."""
import uuid

from ledger.models import MessageReceipt

from .helpers import raw_sql
from .test_close_and_corrections import SIG
from .test_decisions import MorningCase


class OldReadingsKeepTheirMeaningTests(MorningCase):
    def accepted_before_d7(self, slot=1, number="1", value="81.999"):
        """A sterilizer reading the server accepted BEFORE D7 (when 3 and 4 decimals were allowed): the row as that server wrote it."""
        rc = MessageReceipt.objects.create(message_id=uuid.uuid4(), device=self.dev1, person=self.insp1, msg_type="entry.set",
                                           record_id=self.rid, content_hash="x", outcome="accepted", result={})
        raw_sql("INSERT INTO ledger_entry (entry_id, message_id, record_id, part, item_key, slot, value_text, value_num, value_json, author_id,"
                " entered_at, status) VALUES (gen_random_uuid(), %s, %s, 'morning', 'pre.ster', %s, %s, %s::numeric, %s::jsonb, %s, now(), 'applied')",
                (rc.pk, self.rid, slot, value, value, '{"number": "%s"}' % number, self.insp1.pk))

    def test_a_reading_of_81_999_accepted_before_d7_still_counts_and_still_fails(self):
        self.accepted_before_d7()
        st = self.state()
        self.assertTrue(st["complete"], st["missing"])
        self.assertEqual(st["missing"], [])
        self.assertIn("Sterilizer 1: 81.999 °C is below 82 °C", st["fails"])

    def test_a_signed_decision_on_it_does_not_go_out_of_date_by_the_upgrade(self):
        """The decision and the close were made on the record with 81.999; reading it again gives the SAME fingerprint."""
        self.accepted_before_d7()
        fh = self.state()["facts_hash"]
        self.assertEqual(self.decide("may", "Sterilizer 1 re-tested (test)", fh=fh)["outcome"], "accepted")
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": fh})[0]["outcome"], "accepted")
        st = self.state()
        self.assertEqual((st["out_of_date"], st["facts_hash"]), (False, fh))

    def test_a_new_reading_of_81_999_is_still_refused_where_it_is_captured(self):
        r = self.put("pre.ster", 1, {"number": "1", "value": "81.999"})
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "too_many_decimals"))
        self.assertEqual(self.put("pre.ster", 1, {"number": "1", "value": "81.99"})["outcome"], "accepted")
