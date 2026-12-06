"""Codex round 1, finding 3 (13 Nov 2026): the error path of POST /sync still leaked another abattoir's record. Written before the fix.

An inspector outside a record's scope who knows its UUID sends an otherwise valid message of an UNKNOWN type, or one whose
payload is malformed. Dispatch refuses it before any scope check; the fallback then loaded that record, returned its form
version and latest ledger number, and filed the refusal's receipt on it. A duplicate resend by someone else got the first
person's stored answer, record state included. Now nothing about a record is attached or returned unless the caller is in
its scope; the receipt of an out-of-scope caller carries no record."""
from ledger.models import MessageReceipt

from .helpers import entry_msg, msg, results, sync
from .test_decisions import MorningCase


class ErrorPathScopeTests(MorningCase):
    def outsider_sends(self, m):
        r = results(sync(self, self.insp3, self.dev3, [m]))[0]           # insp3 is only at INV-C; the record is INV-A's
        return r, MessageReceipt.objects.get(pk=r["message_id"])

    def test_an_unknown_type_names_nothing_of_another_abattoirs_record(self):
        r, rc = self.outsider_sends(msg("unknown.test", self.rid, {}))
        self.assertEqual(r["outcome"], "rejected")
        self.assertNotIn("record_state", r)
        self.assertIsNone(rc.record_id)

    def test_a_malformed_payload_names_nothing_of_another_abattoirs_record(self):
        r, rc = self.outsider_sends(msg("entry.set", self.rid, {"bogus": 1}, form_version=self.v1.pk))
        self.assertEqual((r["outcome"], r["reason_code"]), ("rejected", "malformed"))
        self.assertNotIn("record_state", r)
        self.assertIsNone(rc.record_id)

    def test_a_decision_with_a_bad_verdict_names_nothing_either(self):
        r, rc = self.outsider_sends(msg("decision.record", self.rid, {"verdict": "perhaps"}, form_version=self.v1.pk))
        self.assertEqual(r["reason_code"], "malformed")
        self.assertNotIn("record_state", r)
        self.assertIsNone(rc.record_id)

    def test_the_same_person_still_gets_the_state_on_an_unknown_type(self):           # the fix must not blind the right person
        r = results(sync(self, self.insp1, self.dev1, [msg("unknown.test", self.rid, {})]))[0]
        self.assertEqual(r["reason_code"], "unknown_message_type")
        self.assertEqual(r["record_state"]["record_id"], self.rid)
        self.assertEqual(MessageReceipt.objects.get(pk=r["message_id"]).record_id, self.rid_uuid())

    def test_a_duplicate_resent_by_someone_else_gets_no_state(self):
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        first = results(sync(self, self.insp1, self.dev1, [m]))[0]
        self.assertIn("record_state", first)
        again = results(sync(self, self.insp3, self.dev3, [m]))[0]                    # the exact same message, another person
        self.assertEqual((again["outcome"], again["reason_code"]), ("rejected", "message_id_reused"))
        self.assertNotIn("record_state", again)
        self.assertNotIn("entry_id", again)

    def test_a_duplicate_resent_by_the_same_person_still_works(self):
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        results(sync(self, self.insp1, self.dev1, [m]))
        again = results(sync(self, self.insp1, self.dev1, [m]))[0]
        self.assertTrue(again["duplicate"])
        self.assertIn("record_state", again)

    def test_a_duplicate_for_a_person_who_has_left_the_abattoir_gets_no_state(self):
        from people.models import Assignment
        m = entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})
        results(sync(self, self.insp1, self.dev1, [m]))
        Assignment.objects.filter(person=self.insp1).update(scope_value="INV-C")      # moved to the other abattoir: out of scope now
        again = results(sync(self, self.insp1, self.dev1, [m]))[0]
        self.assertNotIn("record_state", again)
        self.assertNotIn("entry_id", again)

    def rid_uuid(self):
        import uuid
        return uuid.UUID(self.rid)
