"""Item 7: the decision, the resolution, non-conformances, line holds and releases (R7 to R11, R15).

Every rule the database must hold on its own is ALSO attacked by direct SQL that bypasses the program."""
import re
import uuid

from django.db import DatabaseError, IntegrityError
from django.test import TestCase

from ledger.models import Decision, DecisionResolution, LineHold, LineRelease, MessageReceipt, NonConformance

from .helpers import entry_msg, full_morning_msgs, make_world, now_sa, open_msg, raw_sql, record_id_for, results, sync


class MorningCase(TestCase):
    overrides = None

    def setUp(self):
        make_world(self)
        self.rid = record_id_for(self.ab_a, now_sa().date())
        results(sync(self, self.insp1, self.dev1, [open_msg(self)]))
        rs = results(sync(self, self.insp1, self.dev1, full_morning_msgs(self, self.rid, self.overrides)))
        assert all(r["outcome"] == "accepted" for r in rs), rs

    def send(self, mtype, payload, who=None, dev=None):
        m = {"message_id": str(uuid.uuid4()), "type": mtype, "record_id": self.rid, "entered_at": now_sa().isoformat(timespec="seconds"),
             "payload": payload, "form_version_id": str(self.v1.pk)}
        return results(sync(self, who or self.insp1, dev or self.dev1, [m]))[0], m

    def decide(self, verdict, reasons="", fh=None):
        p = {"verdict": verdict, "reasons": reasons}
        if verdict == "may":                      # a MAY must carry the phone's fingerprint (Codex round 1 appendix): the server's own, here
            p["phone_facts_hash"] = fh or self.state()["facts_hash"]
        return self.send("decision.record", p)[0]

    def resolve(self, text):
        return self.send("resolution.record", {"text": text})[0]

    def nc(self, level, area="Slaughter floor", category="Hygiene", desc="Test finding (test)", imm="Stopped (test)"):
        p = {"area": area, "category": category, "level": level, "description": desc}
        if imm is not None:
            p["immediate_action"] = imm
        return self.send("nc.raise", p)[0]

    def release(self, hold_id, reason="Fixed and re-inspected (test)"):
        return self.send("line.release", {"hold_id": hold_id, "reason": reason})[0]

    def put(self, item, slot, value):
        return results(sync(self, self.insp1, self.dev1, [entry_msg(self, self.rid, item, slot, value)]))[0]

    def state(self):
        self.client.force_login(self.insp1.user)
        return self.client.get(f"/api/v1/records/{self.rid}/state").json()

    def report(self):
        self.client.force_login(self.insp1.user)
        return self.client.get(f"/api/v1/records/{self.rid}/morning-report")

    def receipt(self):
        return MessageReceipt.objects.create(message_id=uuid.uuid4(), device=self.dev1, person=self.insp1, msg_type="test.sql",
                                             record_id=self.rid, content_hash="x", outcome="accepted", result={})


class DecisionTests(MorningCase):
    def test_may_with_nothing_failed_needs_no_reason_and_is_stamped(self):
        """R7, R8, R17: phone L121 L568 (decision recorded with a time stamp by the SERVER)."""
        r = self.decide("may")
        self.assertEqual(r["outcome"], "accepted", r)
        d = Decision.objects.get()
        self.assertEqual((d.verdict, d.decision_seq, d.fails_count, d.missing_count), ("may", 1, 0, 0))
        self.assertIsNotNone(d.received_at)
        self.assertRegex(r["decided_at"], r"T\d\d:\d\d")

    def test_report_and_state_after_may(self):
        """R12: phone L122 L123 L124 L127 L827 (report carries the latest decision, chillers, sterilizers, ante-mortem; Morning is done)."""
        self.decide("may")
        st = self.state()
        self.assertEqual((st["morning_state"], st["decision"]["verdict"], st["out_of_date"]), ("decided_may", "may", False))
        rep = self.report()
        self.assertEqual(rep.status_code, 200)
        body = rep.json()
        self.assertEqual(body["decision"]["verdict"], "may")
        self.assertIn("pre.chiller.temp#1", body["values"])
        self.assertIn("pre.ster#1", body["values"])
        self.assertIn("am.lot#1", body["values"])
        self.assertTrue(body["placeholder_form"])

    def test_not_is_recorded_with_reasons_and_shown(self):
        """R8: phone L144 L145 L568 (NOT recorded; the report shows the reasons)."""
        r = self.decide("not", "Sterilizer below 82 (test)")
        self.assertEqual(r["outcome"], "accepted")
        st = self.state()
        self.assertEqual((st["morning_state"], st["instruction_active"]), ("decided_not", True))
        self.assertEqual(self.report().json()["decision"]["reasons"], "Sterilizer below 82 (test)")

    def test_a_double_tap_records_one_decision(self):
        """phone L541 L552: the same message twice is one decision."""
        r, m = self.send("decision.record", {"verdict": "may", "reasons": "", "phone_facts_hash": self.state()["facts_hash"]})
        again = results(sync(self, self.insp1, self.dev1, [m]))[0]
        self.assertTrue(again["duplicate"])
        self.assertEqual(Decision.objects.count(), 1)

    def test_decision_refused_while_something_is_missing(self):
        """R7 in the program AND the database."""
        self.put("pre.ster", 2, {"clear": True})
        self.assertEqual(self.decide("may")["reason_code"], "decision_incomplete")
        with self.assertRaises(IntegrityError):
            raw_sql("INSERT INTO ledger_decision (decision_id, message_id, record_id, decision_seq, verdict, reasons, facts_hash, fails_count,"
                    " missing_count, decided_by_id, decided_at, received_at) VALUES (gen_random_uuid(), %s, %s, 0, 'may', '', 'x', 0, 1, %s, now(), now())",
                    (self.receipt().pk, self.rid, self.insp1.pk))

    def test_the_database_refuses_not_without_reasons_even_when_the_program_is_bypassed(self):
        """R8 in the database."""
        for verdict, fails, reasons in (("not", 0, ""), ("not", 0, "   "), ("may", 2, "")):
            with self.subTest(verdict=verdict, fails=fails), self.assertRaises(IntegrityError):
                raw_sql("INSERT INTO ledger_decision (decision_id, message_id, record_id, decision_seq, verdict, reasons, facts_hash, fails_count,"
                        " missing_count, decided_by_id, decided_at, received_at) VALUES (gen_random_uuid(), %s, %s, 0, %s, %s, 'x', %s, 0, %s, now(), now())",
                        (self.receipt().pk, self.rid, verdict, reasons, fails, self.insp1.pk))

    def test_decisions_cannot_be_changed(self):
        self.decide("may")
        with self.assertRaisesRegex(DatabaseError, "append-only"):
            raw_sql("UPDATE ledger_decision SET verdict = 'not'")


class FailedItemsDecisionTests(MorningCase):
    overrides = {"pre.ster#2": {"number": "2", "value": "80"}, "pre.floor#1": {"answer": "no"}}

    def test_may_with_failed_items_needs_a_reason(self):
        """R8: phone L135 (blocked without a reason) and L137 (with a reason it is recorded)."""
        self.assertEqual(self.decide("may")["reason_code"], "reasons_required")
        self.assertEqual(self.decide("may", "Corrected on the spot (test)")["outcome"], "accepted")
        self.assertEqual(Decision.objects.get().fails_count, 2)


class InstructionAndResolutionTests(MorningCase):
    def test_after_not_may_is_refused_until_resolved(self):
        """R10: phone L813 L814 L579 L825 L152 L865."""
        self.decide("not", "Sterilizer failed (test)")
        self.assertEqual(self.decide("may", "Corrected (test)")["reason_code"], "needs_resolution")
        self.assertEqual(self.resolve("Sterilizer replaced and re-read at 83 (test)")["outcome"], "accepted")
        self.assertEqual(self.decide("may", "Fixed (test)")["outcome"], "accepted")
        self.assertEqual(self.state()["morning_state"], "decided_may")

    def test_resolution_text_is_required_and_stamped_by_the_server(self):
        """R11: phone L810 L811 L817 L819 L821 (blank and spaces refused; text stored with the decision and a server time)."""
        self.decide("not", "Sterilizer failed (test)")
        for blank in ("", "   "):
            self.assertEqual(self.resolve(blank)["reason_code"], "reasons_required")
        r = self.resolve("Sterilizer replaced (test)")
        self.assertEqual(r["outcome"], "accepted")
        res = DecisionResolution.objects.get()
        self.assertEqual((res.decision.verdict, res.resolution_text), ("not", "Sterilizer replaced (test)"))
        self.assertIsNotNone(res.resolved_at)

    def test_a_double_tap_records_one_resolution(self):
        """phone L823."""
        self.decide("not", "Sterilizer failed (test)")
        r, m = self.send("resolution.record", {"text": "Fixed (test)"})
        self.assertTrue(results(sync(self, self.insp1, self.dev1, [m]))[0]["duplicate"])
        self.assertEqual(DecisionResolution.objects.count(), 1)

    def test_a_resolution_needs_a_not_to_resolve(self):
        self.assertEqual(self.resolve("Nothing to resolve (test)")["reason_code"], "resolution_not_applicable")
        self.decide("may")
        self.assertEqual(self.resolve("Still nothing (test)")["reason_code"], "resolution_not_applicable")

    def test_a_second_not_needs_its_own_resolution(self):
        """R11: phone L844 (the second instruction needs its own resolution; the first one does not count)."""
        self.decide("not", "First (test)")
        self.resolve("First fixed (test)")
        self.decide("may", "Ok (test)")
        self.decide("not", "Second (test)")
        self.assertEqual(self.decide("may", "Ok again (test)")["reason_code"], "needs_resolution")
        self.assertEqual(self.resolve("Second fixed (test)")["outcome"], "accepted")
        self.assertEqual(self.decide("may", "Ok again (test)")["outcome"], "accepted")

    def test_the_history_keeps_every_decision_and_resolution(self):
        """R11: phone L828 L829 L831 (report history: the earlier NOT with its resolution and times, exactly once)."""
        self.decide("not", "Sterilizer failed (test)")
        self.resolve("Sterilizer 2 replaced (test)")
        self.decide("may", "Fixed (test)")
        body = self.report().json()
        self.assertEqual(body["decision"]["verdict"], "may")
        self.assertEqual(len(body["history"]), 1)
        h = body["history"][0]
        self.assertEqual((h["verdict"], h["resolution"]["text"]), ("not", "Sterilizer 2 replaced (test)"))
        self.assertRegex(h["resolution"]["resolved_at"], r"T\d\d:\d\d")
        self.assertEqual(Decision.objects.count(), 2)

    def test_database_refuses_may_after_not_when_bypassing_the_program(self):
        """R10 in the database."""
        self.decide("not", "Failed (test)")
        with self.assertRaisesRegex(DatabaseError, "earlier NOT has no resolution"):
            raw_sql("INSERT INTO ledger_decision (decision_id, message_id, record_id, decision_seq, verdict, reasons, facts_hash, fails_count,"
                    " missing_count, decided_by_id, decided_at, received_at) VALUES (gen_random_uuid(), %s, %s, 0, 'may', 'x', 'x', 0, 0, %s, now(), now())",
                    (self.receipt().pk, self.rid, self.insp1.pk))

    def test_database_refuses_a_resolution_of_an_old_or_resolved_decision(self):
        """R11 in the database: only the latest NOT, once."""
        self.decide("not", "First (test)")
        first = Decision.objects.get()
        self.resolve("Fixed (test)")
        with self.assertRaises(DatabaseError):
            raw_sql("INSERT INTO ledger_decisionresolution (decision_id, record_id, message_id, resolution_text, resolved_by_id, resolved_at_device, resolved_at)"
                    " VALUES (%s, %s, %s, 'again', %s, now(), now())", (first.pk, self.rid, self.receipt().pk, self.insp1.pk))


class NonConformanceTests(MorningCase):
    def test_minor_needs_a_description_but_no_immediate_action(self):
        """R15: phone L277 L279 L285 (a Minor does not stop the line)."""
        self.assertEqual(self.nc("Minor", desc="  ", imm=None)["reason_code"], "reasons_required")
        r = self.nc("Minor", imm=None)
        self.assertEqual(r["outcome"], "accepted")
        self.assertIsNone(r.get("hold_id"))
        self.assertEqual(LineHold.objects.count(), 0)

    def test_major_and_critical_need_the_immediate_action(self):
        """R15: phone L300 L302 (Louis, 10 Nov 2026)."""
        for lvl in ("Major", "Critical"):
            self.assertEqual(self.nc(lvl, imm=None)["reason_code"], "reasons_required", lvl)
            self.assertEqual(self.nc(lvl, imm=" ")["reason_code"], "reasons_required", lvl)

    def test_only_critical_opens_a_hold(self):
        """R15: phone L294 L313 L314 L318 L559 L587 L285."""
        self.nc("Minor", imm=None)
        self.nc("Major")
        self.assertEqual(LineHold.objects.count(), 0)
        r = self.nc("Critical")
        self.assertEqual(LineHold.objects.count(), 1)
        self.assertEqual(r["hold_id"], str(LineHold.objects.get().hold_id))
        self.assertEqual([h["car_number"] for h in self.state()["open_holds"]], [r["car_number"]])

    def test_car_number_is_date_area_running_number(self):
        """phone L284 L322 (YYMMDD-AREA-NNN; the fourth NC of the day in Dispatch is ...-DE-004)."""
        # Batch A, A2 (addendum 11 2.2.1, 16 Nov 2026): the number is now YYMMDD-PPPPPP-AA-NNN (the abattoir's CAR prefix inside,
        # one counter per abattoir and record date). Same date, area and running number as before; the prefix is new.
        yymmdd = now_sa().strftime("%y%m%d")
        self.assertRegex(self.nc("Minor", area="Evisceration", imm=None)["car_number"], rf"^{yymmdd}-A\d{{5}}-EV-001$")
        self.nc("Major", area="Chiller")
        self.nc("Minor", area="Lairage", imm=None)
        self.assertRegex(self.nc("Minor", area="Dispatch", imm=None)["car_number"], rf"^{yymmdd}-A\d{{5}}-DE-004$")
        self.assertEqual(self.nc("Minor", area="Moon", imm=None)["reason_code"], "bad_answer")

    def test_a_double_tap_raises_one_non_conformance(self):
        """phone L576."""
        r, m = self.send("nc.raise", {"area": "Lairage", "category": "Records", "level": "Critical", "description": "x (test)",
                                      "immediate_action": "y (test)"})
        self.assertTrue(results(sync(self, self.insp1, self.dev1, [m]))[0]["duplicate"])
        self.assertEqual((NonConformance.objects.count(), LineHold.objects.count()), (1, 1))

    def test_database_refuses_a_bad_non_conformance_and_makes_holds_itself(self):
        """R15 in the database: a Major without immediate action is refused; a Critical inserted by SQL still gets its hold."""
        with self.assertRaises(IntegrityError):
            raw_sql("INSERT INTO ledger_nonconformance (nc_id, message_id, record_id, car_number, area, category, level, description, immediate_action,"
                    " raised_by_id, raised_at) VALUES (gen_random_uuid(), %s, %s, 'X-1', 'Lairage', 'c', 'Major', 'd', NULL, %s, now())",
                    (self.receipt().pk, self.rid, self.insp1.pk))
        raw_sql("INSERT INTO ledger_nonconformance (nc_id, message_id, record_id, car_number, area, category, level, description, immediate_action,"
                " raised_by_id, raised_at) VALUES (gen_random_uuid(), %s, %s, 'X-2', 'Lairage', 'c', 'Critical', 'd', 'i', %s, now())",
                (self.receipt().pk, self.rid, self.insp1.pk))
        self.assertEqual(LineHold.objects.count(), 1)


class LineHoldTests(MorningCase):
    """Louis, 13 Nov 2026: "there's no absolute hold on any of the production when there is a critical ... the system must go on, and the
    critical must be recorded, but the call to stop anything is with the inspector and veterinarian." A Critical is recorded, alerts and
    shows to the manager; it gates NOTHING. These tests were the R9 and R11 tests (MAY and the resolution refused while a Critical holds
    the line); they now pin the opposite. The hold row stays as the record of an open Critical; a release (with written reasons) is
    optional and gates nothing."""

    def test_may_is_not_refused_while_a_critical_is_open(self):
        """R9 (removed, Louis 13 Nov 2026): phone L564 L566 L861. MAY and NOT are both allowed; the Critical stays open and recorded."""
        hold = self.nc("Critical")["hold_id"]
        self.assertEqual(self.decide("may")["outcome"], "accepted")
        self.assertEqual(self.decide("not", "Inspector and vet stopped the line (test)")["outcome"], "accepted")
        self.assertEqual(len(self.state()["open_holds"]), 1)
        self.assertEqual(self.release(hold)["outcome"], "accepted")

    def test_the_resolution_is_not_refused_while_a_critical_is_open_and_may_still_needs_it(self):
        """R11 (hold condition removed, Louis 13 Nov 2026), R10 (kept: the inspector's own NOT needs its resolution before MAY):
        phone L338 L857 L859 L863 L579 L582. A release needs reasons when it is made, but nothing waits for it."""
        self.decide("not", "Line stopped (test)")
        hold = self.nc("Critical")["hold_id"]
        self.assertEqual(self.decide("may", "x (test)")["reason_code"], "needs_resolution")                  # R10 stands
        self.assertEqual(self.resolve("Floor cleaned (test)")["outcome"], "accepted")                         # not held up by the Critical
        self.assertEqual(self.decide("may", "Corrected (test)")["outcome"], "accepted")                       # not held up either
        self.assertEqual(self.release(hold, reason="  ")["reason_code"], "reasons_required")                  # R15: a release still needs reasons
        self.assertEqual(self.release(hold)["outcome"], "accepted")

    def test_each_critical_has_its_own_hold_and_none_gates_anything(self):
        """Q3 (Louis agreed): each Critical has its own record and its own release; since 13 Nov 2026 no release is needed for anything."""
        h1 = self.nc("Critical")["hold_id"]
        h2 = self.nc("Critical")["hold_id"]
        self.assertNotEqual(h1, h2)
        self.assertEqual(self.decide("may")["outcome"], "accepted")
        self.assertEqual(len(self.state()["open_holds"]), 2)

    def test_a_hold_is_released_once_and_only_in_its_record(self):
        h = self.nc("Critical")["hold_id"]
        self.release(h)
        self.assertEqual(self.release(h)["reason_code"], "hold_not_open")
        self.assertEqual(self.release(str(uuid.uuid4()))["reason_code"], "hold_not_open")

    def test_the_database_no_longer_refuses_may_or_a_resolution_while_a_critical_is_open(self):
        """R9 and R11 in the database (removed, Louis 13 Nov 2026): direct SQL is accepted; R10 (MAY needs the NOT's resolution) still holds there."""
        self.decide("not", "x (test)")
        self.nc("Critical")
        raw_sql("INSERT INTO ledger_decisionresolution (decision_id, record_id, message_id, resolution_text, resolved_by_id, resolved_at_device, resolved_at)"
                " VALUES (%s, %s, %s, 'fixed', %s, now(), now())", (Decision.objects.get().pk, self.rid, self.receipt().pk, self.insp1.pk))
        raw_sql("INSERT INTO ledger_decision (decision_id, message_id, record_id, decision_seq, verdict, reasons, facts_hash, fails_count,"
                " missing_count, decided_by_id, decided_at, received_at) VALUES (gen_random_uuid(), %s, %s, 0, 'may', 'x', 'x', 0, 0, %s, now(), now())",
                (self.receipt().pk, self.rid, self.insp1.pk))
        self.assertEqual(Decision.objects.count(), 2)

    def test_the_database_still_holds_r10_for_the_inspectors_own_stop(self):
        self.decide("not", "x (test)")
        with self.assertRaisesRegex(DatabaseError, "no resolution"):
            raw_sql("INSERT INTO ledger_decision (decision_id, message_id, record_id, decision_seq, verdict, reasons, facts_hash, fails_count,"
                    " missing_count, decided_by_id, decided_at, received_at) VALUES (gen_random_uuid(), %s, %s, 0, 'may', 'x', 'x', 0, 0, %s, now(), now())",
                    (self.receipt().pk, self.rid, self.insp1.pk))

    def test_an_offline_phone_releases_by_the_number_of_its_own_nc_message(self):
        """Item 11: offline, the phone does not know the server's hold number; it names the nc.raise message instead."""
        r, m = self.send("nc.raise", {"area": "Lairage", "category": "c", "level": "Critical", "description": "d (test)", "immediate_action": "i (test)"})
        rel = self.send("line.release", {"nc_message_id": m["message_id"], "reason": "Fixed (test)"})[0]
        self.assertEqual((rel["outcome"], rel["hold_id"]), ("accepted", r["hold_id"]))
        self.assertEqual(self.state()["open_holds"], [])
        self.assertEqual(self.send("line.release", {"nc_message_id": m["message_id"], "reason": "again"})[0]["reason_code"], "hold_not_open")

    def test_release_reason_is_checked_in_the_database(self):
        h = LineHold.objects.get(pk=self.nc("Critical")["hold_id"])
        with self.assertRaises(IntegrityError):
            raw_sql("INSERT INTO ledger_linerelease (hold_id, record_id, message_id, reason, released_by_id, released_at) VALUES (%s, %s, %s, ' ', %s, now())",
                    (h.pk, self.rid, self.receipt().pk, self.insp1.pk))


class StaleDecisionTests(MorningCase):
    def test_a_change_after_the_decision_puts_it_out_of_date_and_withholds_the_report(self):
        """R12: phone L546 L181 L183 L184 L192 L193 L195 (and putting it back makes it current again)."""
        self.decide("may")
        self.put("pre.ster", 2, {"number": "2", "value": "70"})
        st = self.state()
        self.assertEqual((st["out_of_date"], st["morning_state"]), (True, "out_of_date"))
        r = self.report()
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "decision_out_of_date"))
        self.put("pre.ster", 2, {"number": "2", "value": "83"})
        self.assertEqual(self.state()["morning_state"], "decided_may")
        self.put("am.notifiable", 1, {"status": "confirmed", "disease": "Brucellosis"})
        self.assertTrue(self.state()["out_of_date"])
        self.assertEqual(self.decide("may", "Re-checked (test)")["outcome"], "accepted")
        body = self.report().json()
        self.assertEqual(body["values"]["am.notifiable#1"], {"status": "confirmed", "disease": "Brucellosis"})
        self.assertEqual(self.state()["morning_state"], "decided_may")

    def test_no_decision_no_report(self):
        self.assertEqual(self.report().json()["reason_code"], "no_decision")


class CriticalItemByDataTests(MorningCase):
    def test_a_failed_critical_item_no_longer_blocks_may(self):
        """Louis, 14 Nov 2026 (addendum 08, Q4: "Agree remove"): the rule critical_item_failed is REMOVED from both rule copies. A form
        item marked Critical that fails is an ordinary failed item: MAY needs a written reason (R8) and is then accepted. (Was: design 2.3,
        a failed Critical item blocked MAY outright; proved with a test-only form.)"""
        from formdefs.loader import publish, load_form_file
        import json
        from .helpers import V1_FILE
        d = json.loads(V1_FILE.read_text())
        d["version_no"] = 5
        for it in d["items"]:
            if it["item_key"] == "pre.soap":
                it["critical"] = True
        v5 = publish(load_form_file(d))
        rid = record_id_for(self.ab_a, now_sa().date(), "Shift 5")
        results(sync(self, self.insp1, self.dev1, [open_msg(self, shift="Shift 5", form_version=v5.pk)]))
        msgs = full_morning_msgs(self, rid, {"pre.soap#1": {"answer": "no"}})
        for m in msgs:
            m["form_version_id"] = str(v5.pk)
        results(sync(self, self.insp1, self.dev1, msgs))
        self.rid = rid
        self.v1 = v5
        self.assertEqual(self.decide("may", "")["reason_code"], "reasons_required")          # R8 as for any failed item
        self.assertEqual(self.decide("may", "Reason given (test)")["outcome"], "accepted")
