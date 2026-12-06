"""Codex round 1, finding 5 (13 Nov 2026): the phone must be able to tell, for each answer it shows, the ledger number of THAT
answer (not just the newest number of the whole day), so its "I have seen up to here" never moves past an answer it never showed.
The server's picture of a record therefore carries `value_seqs`: for every answer that counts now, the ledger number of the entry
that made it. Written before the change; failed (no such field)."""
from ledger.models import LedgerEvent

from .helpers import entry_msg, results, sync
from .test_decisions import MorningCase


class ValueSeqsTests(MorningCase):
    def seq_of(self, entry_id):
        return LedgerEvent.objects.get(record_id=self.rid, event_type="entry", ref_id=entry_id).chain_seq

    def test_every_value_names_the_ledger_number_of_the_entry_that_made_it(self):
        st = self.state()
        self.assertEqual(set(st["value_seqs"]), set(st["values"]))
        r = self.put("pre.floor", 1, {"answer": "no"})
        st = self.state()
        self.assertEqual(st["value_seqs"]["pre.floor#1"], r["chain_seq"])
        self.assertLessEqual(st["value_seqs"]["pre.soap#1"], r["chain_seq"])
        self.assertLessEqual(max(st["value_seqs"].values()), st["last_chain_seq"])

    def test_a_changed_answer_gets_the_new_number_and_an_unrelated_answer_keeps_its_own(self):
        before = self.state()["value_seqs"]
        r = self.put("pre.floor", 1, {"answer": "no"})
        after = self.state()["value_seqs"]
        self.assertGreater(after["pre.floor#1"], before["pre.floor#1"])
        self.assertEqual(after["pre.soap#1"], before["pre.soap#1"])

    def test_a_held_answer_does_not_move_the_number(self):
        seen = self.state()["last_chain_seq"]
        first = self.put("pre.floor", 1, {"answer": "no"})
        held = results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"}, base=seen)]))[0]
        self.assertEqual(held["outcome"], "held")
        self.assertEqual(self.state()["value_seqs"]["pre.floor#1"], first["chain_seq"])

    def test_a_cleared_answer_has_no_number(self):
        self.put("pre.floor", 1, {"clear": True})
        st = self.state()
        self.assertNotIn("pre.floor#1", st["values"])
        self.assertNotIn("pre.floor#1", st["value_seqs"])
