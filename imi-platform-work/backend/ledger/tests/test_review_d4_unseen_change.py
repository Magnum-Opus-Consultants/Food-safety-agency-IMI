"""Review decision D4 (13 Nov 2026), decided on technical grounds, written before the change.

"First change wins" is skipped when a phone sends no ledger number (a phone that has not seen the day since it began): that
phone's answer simply becomes the latest. That stays (note 05, 13.1). But the regional manager is shown it: on the ledger
view, the line of such an answer says "changed without seeing the earlier answer" when another person's answer to the same
question was already there. Display only: no ledger row, no hash and no stored value changes."""
from ledger.models import Entry, LedgerEvent

from .helpers import entry_msg, results, sync
from .test_decisions import MorningCase

TEXT = "changed without seeing the earlier answer"


class UnseenChangeTests(MorningCase):
    def ledger(self):
        self.client.force_login(self.rm.user)
        return self.client.get(f"/api/v1/records/{self.rid}/ledger").json()

    def flagged(self):
        return [e for e in self.ledger()["events"] if e.get("changed_unseen")]

    def other_person_changes(self, item, slot, value, base=None):
        return results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, item, slot, value, base=base)]))[0]

    def test_another_persons_change_sent_with_no_ledger_number_is_marked(self):
        r = self.other_person_changes("pre.floor", 1, {"answer": "no"})
        self.assertEqual(r["outcome"], "accepted", r)                    # first change wins is skipped: it is simply the latest
        f = self.flagged()
        self.assertEqual(len(f), 1, [e["what"] for e in f])
        self.assertIn("pre.floor", f[0]["what"])
        self.assertEqual(f[0]["changed_unseen_text"], TEXT)

    def test_every_line_says_so_either_way(self):
        self.other_person_changes("pre.floor", 1, {"answer": "no"})
        self.assertTrue(all(e["changed_unseen"] in (True, False) for e in self.ledger()["events"]))

    def test_a_first_answer_has_no_earlier_answer_and_is_not_marked(self):
        self.assertEqual(self.flagged(), [])                              # the whole base day was typed with no ledger number
        self.other_person_changes("pre.soap", 2, {"answer": "yes"})       # slot 2 of soap: nobody answered it before
        self.assertEqual(self.flagged(), [])

    def test_a_change_that_names_the_ledger_number_it_saw_is_not_marked(self):
        seen = self.state()["last_chain_seq"]
        r = self.other_person_changes("pre.floor", 1, {"answer": "no"}, base=seen)
        self.assertEqual(r["outcome"], "accepted")
        self.assertEqual(self.flagged(), [])

    def test_a_held_change_is_not_marked(self):
        """A held change DID name a number (that is how it was held); the manager settles it, it is not 'unseen'."""
        seen = self.state()["last_chain_seq"]
        self.other_person_changes("pre.floor", 1, {"answer": "no"}, base=seen)
        r = results(sync(self, self.insp1, self.dev1, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"}, base=seen)]))[0]
        self.assertEqual(r["outcome"], "held", r)
        self.assertEqual(self.flagged(), [])

    def test_a_persons_own_change_with_no_ledger_number_is_not_marked(self):
        self.put("pre.floor", 1, {"answer": "no"})                        # insp1 again, no number: their own earlier answer
        self.assertEqual(self.flagged(), [])

    def test_it_is_display_only(self):
        self.other_person_changes("pre.floor", 1, {"answer": "no"})
        before = [(e.chain_seq, bytes(e.row_hash)) for e in LedgerEvent.objects.filter(record_id=self.rid).order_by("chain_seq")]
        rows_before = list(Entry.objects.filter(record_id=self.rid).order_by("entered_at").values_list("entry_id", "status", "base_chain_seq"))
        v = self.ledger()
        self.assertTrue(v["chain_check"]["ok"])
        self.assertEqual(before, [(e.chain_seq, bytes(e.row_hash)) for e in LedgerEvent.objects.filter(record_id=self.rid).order_by("chain_seq")])
        self.assertEqual(rows_before, list(Entry.objects.filter(record_id=self.rid).order_by("entered_at").values_list("entry_id", "status", "base_chain_seq")))
        self.assertEqual(self.state()["values"]["pre.floor#1"], {"answer": "no"})        # the value still counts: it is the latest
