"""Codex round 1, appendix (13 Nov 2026): the settlement trigger checked the settler's scope against NEW.record_id without
confirming that the conflict case belongs to that record. No HTTP route could do it (the route supplies the case's own record),
but a settlement written straight into the database by a manager of ANOTHER abattoir, naming his own abattoir's record,
passed the scope check. Written before the migration; failed."""
from django.db import DatabaseError

from ledger.models import ConflictSettlement

from .helpers import entry_msg, now_sa, open_msg, raw_sql, record_id_for, results, sync
from .test_decisions import MorningCase


class SettlementConsistencyTests(MorningCase):
    def setUp(self):
        super().setUp()
        self.seen = self.state()["last_chain_seq"]
        self.put("pre.floor", 1, {"answer": "no"})                      # inspector 1's change arrives first

    def by2(self, value, base):
        return results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "pre.floor", 1, value, base=base)]))[0]

    def settle(self, who, case_id, outcome):
        self.client.force_login(who.user)
        return self.client.post(f"/api/v1/manager/conflicts/{case_id}/settle", {"outcome": outcome, "note": "Checked (test)"}, content_type="application/json")

    def test_the_database_refuses_a_settlement_that_names_another_record_than_its_case(self):
        case = self.by2({"answer": "yes"}, base=self.seen)["case_id"]
        results(sync(self, self.insp3, self.dev3, [open_msg(self, abattoir=self.ab_c)]))          # a day at the OTHER abattoir
        other = record_id_for(self.ab_c, now_sa().date())
        # rm2 is the regional manager of the other province: in scope of `other`, not of the case's record
        with self.assertRaisesRegex(DatabaseError, "does not belong"):
            raw_sql("INSERT INTO ledger_conflictsettlement (case_id, record_id, outcome, settled_by_id, settled_at, note) VALUES (%s, %s, 'keep_current', %s, now(), 'x')",
                    (case, other, self.rm_s.pk))
        self.assertEqual(ConflictSettlement.objects.count(), 0)

    def test_a_settlement_for_its_own_record_by_the_right_manager_still_goes_through(self):
        case = self.by2({"answer": "yes"}, base=self.seen)["case_id"]
        self.assertEqual(self.settle(self.rm, case, "keep_current").status_code, 200)
