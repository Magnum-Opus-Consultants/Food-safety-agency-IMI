"""Batch A part 1, item A1 (design addendum 11 v2.5; brief 12): the raise details in `nc_detail`.

Louis's rulings tested here: a raise is never refused for its dates or its recipient (R-N2, R-N3); a Critical never blocks any recording
(13 Nov 2026); the built non-conformance table is never altered, so old records keep a clean chain (R-N8). Invented data only."""
import datetime
import uuid

from django.db import DatabaseError, connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase

from alerts.models import Alert
from ledger.models import LineHold, MessageReceipt, NcDetail, NonConformance
from people.models import Assignment, Person

from .helpers import full_morning_msgs, make_world, now_sa, open_msg, raw_sql, record_id_for, results, sync
from .test_decisions import MorningCase

BASE_LEDGER = "0027_vet_decision_rules"          # the last ledger step of the base branch (imi-p2-fixes 667a139)


def chain_problems(rid):
    return raw_sql("SELECT bad_seq, problem FROM imi_verify_chain(%s)", [str(rid)])


class A1Case(MorningCase):
    def raise_nc(self, level="Major", who=None, dev=None, **extra):
        p = {"area": "Slaughter floor", "category": "Hygiene", "level": level, "description": "Invented finding (test)"}
        if level != "Minor":
            p["immediate_action"] = "Invented action (test)"
        p.update(extra)
        return self.send("nc.raise", p, who=who, dev=dev)[0]

    def today(self):
        return now_sa().date()


class A1DetailsStoredTests(A1Case):
    def test_due_before_observed_is_stored_with_a_flag_never_refused(self):
        t = self.today()
        r = self.raise_nc(observed_on=t.isoformat(), due_on=(t - datetime.timedelta(days=2)).isoformat())
        self.assertEqual(r["outcome"], "accepted", r)
        d = NcDetail.objects.get()
        self.assertEqual((d.observed_on, d.due_on), (t, t - datetime.timedelta(days=2)))
        self.assertIn("due_before_observed", d.date_flags)
        self.assertEqual(d.car_ref, NonConformance.objects.get().car_number)

    def test_observed_in_the_future_or_long_ago_is_flagged_not_refused(self):
        t = self.today()
        r1 = self.raise_nc(observed_on=(t + datetime.timedelta(days=1)).isoformat(), due_on=(t + datetime.timedelta(days=5)).isoformat())
        r2 = self.raise_nc(observed_on=(t - datetime.timedelta(days=8)).isoformat(), due_on=(t + datetime.timedelta(days=5)).isoformat())
        r3 = self.raise_nc(observed_on=(t - datetime.timedelta(days=7)).isoformat(), due_on=(t + datetime.timedelta(days=5)).isoformat())
        self.assertEqual([r["outcome"] for r in (r1, r2, r3)], ["accepted"] * 3)
        self.assertIn("observed_in_future", r1["flags"])
        self.assertIn("observed_long_ago", r2["flags"])
        self.assertEqual(r3["flags"], [])                       # exactly 7 days back is inside the safe setting

    def test_the_old_phone_payload_still_works_type_abattoir_due_date_not_set(self):
        r = self.raise_nc(level="Minor")
        self.assertEqual(r["outcome"], "accepted", r)
        d = NcDetail.objects.get()
        self.assertEqual((d.recipient_type, d.due_on, d.observed_on, d.recipient, d.replaces_car_ref), ("abattoir", None, None, "", None))
        self.assertEqual(d.date_flags, ["due_date_not_set"])

    def test_all_new_keys_are_stored(self):
        t = self.today()
        r = self.raise_nc(observed_on=t.isoformat(), due_on=(t + datetime.timedelta(days=7)).isoformat(), clause="Reg 75 (invented)",
                          recipient_type="supplier", recipient="Invented Feed Co, sales manager")
        self.assertEqual(r["outcome"], "accepted", r)
        d = NcDetail.objects.get()
        self.assertEqual((d.clause, d.recipient_type, d.recipient), ("Reg 75 (invented)", "supplier", "Invented Feed Co, sales manager"))
        self.assertEqual((d.date_flags, d.flags), ([], []))

    def test_only_a_malformed_value_is_refused(self):
        self.assertEqual(self.raise_nc(due_on="next Tuesday")["reason_code"], "malformed")
        self.assertEqual(self.raise_nc(recipient_type="the moon")["reason_code"], "malformed")
        self.assertEqual(self.raise_nc(recipient_type="supplier", recipient_person_id=str(self.insp2.pk))["reason_code"], "malformed")
        self.assertEqual(self.raise_nc(clause="x" * 121)["reason_code"], "malformed")
        self.assertEqual(NonConformance.objects.count(), 0)     # a refused raise writes nothing at all
        self.assertEqual(NcDetail.objects.count(), 0)

    def test_a_raiser_naming_himself_as_fsa_staff_recipient_is_stored_and_flagged(self):
        r = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(self.insp1.pk), recipient="inspector")
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertIn("raiser_is_recipient", r["flags"])
        self.assertEqual(NcDetail.objects.get().recipient_person, self.insp1)

    def test_an_fsa_staff_recipient_who_is_another_person_is_stored(self):
        r = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))
        self.assertEqual((r["outcome"], r["flags"][-1:]), ("accepted", ["due_date_not_set"]))
        self.assertEqual(NcDetail.objects.get().recipient_person, self.insp2)
        r2 = self.raise_nc(recipient_type="fsa_staff", recipient_person_id=str(uuid.uuid4()))
        self.assertEqual(r2["outcome"], "accepted", r2)
        self.assertIn("recipient_person_unknown", r2["flags"])

    def test_a_bad_replacement_reference_is_stored_and_flagged(self):
        r = self.raise_nc(replaces_car_ref="000000-NOPE-001")
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertIn("replaces_unknown", r["flags"])
        first = self.raise_nc()
        r2 = self.raise_nc(replaces_car_ref=first["car_number"])
        self.assertEqual(r2["outcome"], "accepted", r2)
        self.assertIn("replaces_not_to_be_replaced", r2["flags"])     # nothing is withdrawn yet (A6)
        self.assertEqual(NcDetail.objects.get(car_ref=r2["car_number"]).replaces_car_ref, first["car_number"])


class A1CriticalTests(A1Case):
    def test_a_critical_raise_still_alerts_once_and_blocks_nothing(self):
        t = self.today()
        r = self.raise_nc(level="Critical", due_on=t.isoformat(), observed_on=t.isoformat())
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(Alert.objects.filter(alert_type="critical_nc").count(), 1)
        self.assertEqual(LineHold.objects.count(), 1)
        self.assertEqual(self.put("pre.floor", 1, {"answer": "yes"})["outcome"], "accepted")      # recording goes on
        self.assertEqual(self.decide("may")["outcome"], "accepted")                              # a Critical gates nothing

    def test_a_replacement_raised_at_critical_alerts_again(self):
        first = self.raise_nc(level="Critical")
        r = self.raise_nc(level="Critical", replaces_car_ref=first["car_number"])
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(Alert.objects.filter(alert_type="critical_nc", joined_to__isnull=True).count(), 2)

    def test_the_new_keys_are_accepted_under_may_not_commence(self):
        self.decide("not", "Invented reason (test)")
        t = self.today()
        r = self.raise_nc(level="Major", observed_on=t.isoformat(), due_on=(t + datetime.timedelta(days=3)).isoformat(),
                          recipient_type="service_provider", recipient="Invented Pest Control, technician", clause="c (test)")
        self.assertEqual(r["outcome"], "accepted", r)
        self.assertEqual(NcDetail.objects.get().recipient_type, "service_provider")


class A1DatabaseRuleTests(A1Case):
    def test_nc_detail_cannot_be_updated_deleted_or_truncated(self):
        self.raise_nc()
        for sql in ("UPDATE ledger_ncdetail SET due_on = '2027-01-04'", "DELETE FROM ledger_ncdetail", "TRUNCATE ledger_ncdetail CASCADE"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                raw_sql(sql)
        self.assertEqual(NcDetail.objects.count(), 1)

    def test_every_detail_row_is_a_ledger_line_and_the_chain_holds(self):
        self.raise_nc()
        self.raise_nc(level="Critical", recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))
        from ledger.models import LedgerEvent
        self.assertEqual(LedgerEvent.objects.filter(record_id=self.rid, event_type="nc_detail").count(), 2)
        self.assertEqual(chain_problems(self.rid), [])
        # tamper evidence: the check names a changed detail row (triggers off, as an owner could)
        raw_sql("SET CONSTRAINTS ALL IMMEDIATE")
        raw_sql("ALTER TABLE ledger_ncdetail DISABLE TRIGGER no_change")
        raw_sql("UPDATE ledger_ncdetail SET clause = 'changed'")
        raw_sql("ALTER TABLE ledger_ncdetail ENABLE TRIGGER no_change")
        self.assertEqual(chain_problems(self.rid)[0][1], "content changed")

    def _raw_nc(self, raised_by, car="X-9"):
        rc = MessageReceipt.objects.create(message_id=uuid.uuid4(), device=self.dev1, person=self.insp1, msg_type="test.sql",
                                           record_id=self.rid, content_hash="x", outcome="accepted", result={})
        nid = uuid.uuid4()
        raw_sql("INSERT INTO ledger_nonconformance (nc_id, message_id, record_id, car_number, area, category, level, description,"
                " immediate_action, raised_by_id, raised_at) VALUES (%s, %s, %s, %s, 'Lairage', 'c', 'Minor', 'd', NULL, %s, now())",
                (nid, rc.pk, self.rid, car, raised_by.pk))
        return nid

    def _raw_detail(self, nid, car, rid=None):
        raw_sql("INSERT INTO ledger_ncdetail (nc_id, record_id, car_ref, clause, recipient_type, recipient, date_flags, flags, recorded_at)"
                " VALUES (%s, %s, %s, '', 'abattoir', '', '[]', '[]', now())", (nid, rid or self.rid, car))

    def test_the_database_holds_the_rules_on_its_own(self):
        nid = self._raw_nc(self.insp1)
        with self.assertRaises(DatabaseError):
            self._raw_detail(nid, "OTHER-NUMBER")                        # not its own CAR number (IMI30)
        with self.assertRaises(DatabaseError):
            self._raw_detail(uuid.uuid4(), "X-9")                        # no such non-conformance (IMI30)
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_ncdetail (nc_id, record_id, car_ref, clause, recipient_type, recipient, date_flags, flags, recorded_at)"
                    " VALUES (%s, %s, 'X-9', '', 'auditor', '', '[]', '[]', now())", (nid, self.rid))   # unknown recipient type (CHECK)
        self._raw_detail(nid, "X-9")
        self.assertEqual(NcDetail.objects.count(), 1)

    def test_raise_details_need_a_signed_in_inspector_of_the_abattoir(self):
        """Brief 12 rule 8: role, scope AND has_login."""
        nologin = Person.create_with_user("nologin-insp", "nologin (invented)", password=None, has_login=False)
        Assignment.objects.create(person=nologin, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        with self.assertRaises(DatabaseError):
            self._raw_detail(self._raw_nc(nologin, "X-10"), "X-10")      # no login (IMI31)
        with self.assertRaises(DatabaseError):
            self._raw_detail(self._raw_nc(self.insp3, "X-11"), "X-11")   # inspector of another abattoir (IMI31)
        with self.assertRaises(DatabaseError):
            self._raw_detail(self._raw_nc(self.rm, "X-12"), "X-12")      # a regional manager is not the inspector (IMI31)


class A1UpgradeTests(TestCase):
    """CP1: a database that already holds days with non-conformances is upgraded, then the chain check finds 0 problems on every record.
    Runs inside the test database's own transaction (rolled back afterwards): back to the base's last ledger step, invented old days,
    then forward to this branch's last step."""

    def _migrate(self, target):
        raw_sql("SET CONSTRAINTS ALL IMMEDIATE")
        ex = MigrationExecutor(connection)
        ex.loader.build_graph()
        ex.migrate(target)

    def test_upgrade_with_old_non_conformances_keeps_every_chain_clean(self):
        ex = MigrationExecutor(connection)
        leaf = [n for n in ex.loader.graph.leaf_nodes() if n[0] == "ledger"]
        self._migrate([("ledger", BASE_LEDGER)])
        try:
            self.assertNotIn("ledger_ncdetail", connection.introspection.table_names())
            make_world(self)
            rids = []
            for ab, insp, dev in ((self.ab_a, self.insp1, self.dev1), (self.ab_c, self.insp3, self.dev3)):
                rid = record_id_for(ab, now_sa().date())
                results(sync(self, insp, dev, [open_msg(self, abattoir=ab)]))
                results(sync(self, insp, dev, full_morning_msgs(self, rid)))
                for i, level in enumerate(("Minor", "Critical")):     # the base program's raise, written as the base wrote it
                    rc = MessageReceipt.objects.create(message_id=uuid.uuid4(), device=dev, person=insp, msg_type="nc.raise",
                                                       record_id=rid, content_hash="x", outcome="accepted", result={})
                    raw_sql("INSERT INTO ledger_nonconformance (nc_id, message_id, record_id, car_number, area, category, level, description,"
                            " immediate_action, raised_by_id, raised_at) VALUES (gen_random_uuid(), %s, %s, %s, 'Lairage', 'c', %s,"
                            " 'old finding (test)', 'old action (test)', %s, now())", (rc.pk, rid, f"OLD-LA-00{i + 1}", level, insp.pk))
                self.assertEqual(chain_problems(rid), [])
                rids.append(rid)
        finally:
            self._migrate(leaf)
        self.assertIn("ledger_ncdetail", connection.introspection.table_names())
        for rid in rids:
            self.assertEqual(chain_problems(rid), [], rid)
        self.assertEqual((NonConformance.objects.count(), NcDetail.objects.count()), (4, 0))     # old rows untouched, no detail row
        # the old day takes a new raise after the upgrade, and its chain still checks clean
        m = {"message_id": str(uuid.uuid4()), "type": "nc.raise", "record_id": rids[0], "entered_at": now_sa().isoformat(timespec="seconds"),
             "form_version_id": str(self.v1.pk), "payload": {"area": "Lairage", "category": "c", "level": "Minor", "description": "new (test)"}}
        self.assertEqual(results(sync(self, self.insp1, self.dev1, [m]))[0]["outcome"], "accepted")
        self.assertEqual(chain_problems(rids[0]), [])
        # old non-conformances still show on the phone's state ("due date not set" comes from the missing detail row)
        self.client.force_login(self.insp1.user)
        st = self.client.get(f"/api/v1/records/{rids[0]}/state").json()
        self.assertEqual(len(st["non_conformances"]), 3)
