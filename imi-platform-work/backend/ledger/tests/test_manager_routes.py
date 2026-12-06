"""Item 10: the manager page's data. Today's mornings in scope, open alerts and 'I have seen this', one record's ledger."""
from django.test import TestCase

from alerts.models import Alert, AlertAck

from .helpers import open_msg, record_id_for, results, sync, now_sa
from .test_decisions import MorningCase


class ManagerTodayTests(MorningCase):
    def get(self, who, url):
        self.client.force_login(who.user)
        return self.client.get(url)

    def test_today_lists_the_mornings_in_scope_with_their_state(self):
        self.decide("not", "Sterilizer failed (test)")
        r = self.get(self.rm, "/api/v1/manager/today")
        self.assertEqual(r.status_code, 200)
        rows = r.json()["records"]
        self.assertEqual([x["record_id"] for x in rows], [self.rid])
        row = rows[0]
        self.assertEqual((row["abattoir_code"], row["morning_state"], row["instruction_active"]), ("INV-A", "decided_not", True))
        self.assertEqual(row["decision"]["decided_by"], "insp1 (invented)")
        self.assertRegex(row["decision"]["decided_at"], r"T\d\d:\d\d")

    def test_another_province_sees_nothing_of_it(self):
        self.assertEqual(self.get(self.rm_s, "/api/v1/manager/today").json()["records"], [])

    def test_a_national_manager_sees_it(self):
        self.assertEqual(len(self.get(self.imi, "/api/v1/manager/today").json()["records"]), 1)

    def test_an_inspector_and_a_peo_cannot_use_the_manager_routes(self):
        for who in (self.insp1, self.peo):
            self.assertEqual(self.get(who, "/api/v1/manager/today").status_code, 403)
            self.assertEqual(self.get(who, "/api/v1/manager/alerts").status_code, 403)

    def test_a_bad_date_is_refused(self):
        self.assertEqual(self.get(self.rm, "/api/v1/manager/today?date=yesterday").status_code, 400)


class ManagerAlertTests(MorningCase):
    def setUp(self):
        super().setUp()
        self.decide("not", "Failed (test)")
        self.put("am.notifiable", 1, {"status": "suspected", "disease": "Brucellosis"})
        self.put("am.notifiable", 1, {"status": "confirmed", "disease": "Brucellosis"})

    def alerts(self, who):
        self.client.force_login(who.user)
        return self.client.get("/api/v1/manager/alerts").json()["alerts"]

    def test_open_alerts_in_scope_with_their_updates(self):
        """CHANGED ON PURPOSE on 13 Nov 2026 (Louis, answer 2): 'confirmed' after 'suspected' is its own alert (a second e-mail),
        so the list holds the suspected alert and the confirmed alert side by side; a repeat of a status is the 'update'."""
        self.put("am.notifiable", 1, {"status": "confirmed", "disease": "Brucellosis"})      # a repeat of the same status
        a = self.alerts(self.rm)
        self.assertEqual(sorted(x["alert_type"] for x in a), ["may_not_commence", "notifiable_disease", "notifiable_disease"])
        nd = sorted([x for x in a if x["alert_type"] == "notifiable_disease"], key=lambda x: x["disease_status"])
        self.assertEqual([(x["disease_status"], x["updates"]) for x in nd], [("confirmed", 1), ("suspected", 0)])
        self.assertEqual(self.alerts(self.rm_s), [])

    def test_i_have_seen_this_records_who_and_when_once(self):
        aid = [x for x in self.alerts(self.rm) if x["alert_type"] == "may_not_commence"][0]["alert_id"]
        r = self.client.post(f"/api/v1/manager/alerts/{aid}/ack")
        self.assertEqual(r.status_code, 200)
        again = self.client.post(f"/api/v1/manager/alerts/{aid}/ack")
        self.assertEqual(again.status_code, 200)
        self.assertEqual(AlertAck.objects.filter(alert_id=aid).count(), 1)
        seen = [x for x in self.alerts(self.rm) if x["alert_id"] == aid][0]["seen_by"]
        self.assertEqual(seen[0]["by"], "rm1 (invented)")
        self.assertRegex(seen[0]["at"], r"T\d\d:\d\d")

    def test_an_assistant_rm_may_read_but_not_acknowledge(self):
        aid = self.alerts(self.arm)[0]["alert_id"]
        self.assertEqual(self.client.post(f"/api/v1/manager/alerts/{aid}/ack").status_code, 403)

    def test_a_manager_out_of_scope_cannot_acknowledge(self):
        aid = self.alerts(self.rm)[0]["alert_id"]
        self.client.force_login(self.rm_s.user)
        self.assertIn(self.client.post(f"/api/v1/manager/alerts/{aid}/ack").status_code, (403, 404))
        self.assertEqual(AlertAck.objects.count(), 0)


class LedgerViewTests(MorningCase):
    def test_the_ledger_of_one_record_in_order_with_the_chain_check(self):
        self.decide("not", "Failed (test)")
        self.client.force_login(self.rm.user)
        r = self.client.get(f"/api/v1/records/{self.rid}/ledger")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        seqs = [e["chain_seq"] for e in body["events"]]
        self.assertEqual(seqs, list(range(1, len(seqs) + 1)))
        self.assertEqual(body["events"][-1]["event_type"], "decision")
        self.assertEqual(body["chain_check"], {"ok": True, "first_bad_line": None, "problem": None})
        self.assertIn("pre.ster", " ".join(e["what"] for e in body["events"]))

    def test_an_inspector_cannot_read_the_ledger_view_and_another_province_cannot_either(self):
        for who in (self.insp1, self.rm_s):
            self.client.force_login(who.user)
            self.assertEqual(self.client.get(f"/api/v1/records/{self.rid}/ledger").status_code, 403)
