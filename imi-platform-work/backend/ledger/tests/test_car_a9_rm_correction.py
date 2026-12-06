"""Batch A part 2, item A9 (design addendum 11 v2.6, 2.3 step 8, 2.5, N2; D4, D5; Louis Q2; brief 12 style): the regional manager's
24-hour correction of a CAR's wording AND level.

Louis's rulings tested here: only the regional manager corrects, within 72 hours (server time; Louis 19 Nov 2026, it was 24); after that there is NO correction, the
CAR is withdrawn and a new one raised (Q2); the old wording is history (append-only), never on a print; a level raised to Critical alerts
ONCE per non-conformance (D4); a corrected CAR is re-printed "Revision 1" (D5); a Critical gates nothing (13 Nov 2026); the signed Morning
is never touched (R-N6). Invented data only."""
import uuid

from django.db import DatabaseError

from alerts.models import Alert
from ledger.models import LineHold, NcCriticalState, NcWordingCorrection, NonConformance, Notification
from people.models import Assignment, Person

from .helpers import raw_sql
from .test_car_a1_raise_details import chain_problems
from .test_car_a3_issue_and_prints import SIG
from .test_car_a8_review_and_close import A8Case

# Louis 19 Nov 2026: correction window 72 hours (CHANGED ON PURPOSE from 24): every boundary here comes from the ONE constant
from ledger.carcorrect import CORRECTION_WINDOW_HOURS  # noqa: E402
DAY = CORRECTION_WINDOW_HOURS * 3600                       # the whole correction window, in seconds (the name kept from the 24-hour days)


class A9Case(A8Case):
    def correct(self, number, who=None, reason="Wrong wording on the CAR (test)", **changes):
        c = self.car(number)
        self.client.force_login((who or self.rm).user)
        return self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/correct", {**changes, "reason": reason},
                                content_type="application/json")

    def arrived_ago(self, number, seconds):
        """TEST ONLY: make this raise reach the server `seconds` before the database's clock (the test runs in one transaction, so the
        database's now() is fixed: the boundary is exact). The receipt is append-only, so its guard is switched off for this one line
        inside the test's own rolled-back transaction; the receipt is not on the chain."""
        nc_id = self.car(number)["nc_id"]
        raw_sql("SET CONSTRAINTS ALL IMMEDIATE")              # no pending checks, so the table's trigger can be switched for one line
        raw_sql("ALTER TABLE ledger_messagereceipt DISABLE TRIGGER no_change")
        raw_sql("UPDATE ledger_messagereceipt SET received_at = now() - make_interval(secs => %s)"
                " WHERE message_id = (SELECT message_id FROM ledger_nonconformance WHERE nc_id = %s)", [seconds, nc_id])
        raw_sql("ALTER TABLE ledger_messagereceipt ENABLE TRIGGER no_change")

    def row(self, number, who=None):
        return next(r for r in self.register(who or self.rm).json()["rows"] if r["N2"] == number)

    def critical_alerts(self, number):
        nc_id = self.car(number)["nc_id"]
        return Alert.objects.filter(alert_type="critical_nc", cause_id=nc_id).count()

    def raw_correction(self, number, who, level="Major", imm="x", desc="raw (test)"):
        c = self.car(number)
        raw_sql("INSERT INTO ledger_ncwordingcorrection (correction_id, nc_id, record_id, message_id, corrected_by_id, correction_no, area,"
                " category, level, description, immediate_action, clause, previous, reason, after_issue, recorded_at)"
                " VALUES (gen_random_uuid(), %s, %s, %s, %s, 0, 'Lairage', 'c', %s, %s, %s, '', '{}', 'r', false, now())",
                (c["nc_id"], self.rid, self.receipt().pk, who.pk, level, desc, imm))


class A9WindowTests(A9Case):
    def test_71h59m_after_arrival_is_accepted_72h01m_is_refused_with_the_withdraw_offer(self):
        a = self.raise_nc(due_on=self.due)["car_number"]
        b = self.raise_nc(due_on=self.due)["car_number"]
        self.assertEqual(CORRECTION_WINDOW_HOURS, 72)                         # Louis 19 Nov 2026: 72 hours
        self.arrived_ago(a, DAY - 60)                                          # 71 h 59 min: allowed
        self.arrived_ago(b, DAY + 60)                                          # 72 h 01 min: refused
        r = self.correct(a, description="Corrected wording (test)")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.correct(b, description="Corrected wording (test)")
        self.assertEqual((r.status_code, r.json()["reason_code"], r.json()["offer"]), (409, "correction_window_closed", "withdraw_and_raise_new"))
        self.assertEqual(NcWordingCorrection.objects.count(), 1)
        self.assertEqual(self.withdraw(b, self.rm).status_code, 200)          # the route that replaces it (Q2) still works
        self.arrived_ago(a, DAY + 60)
        with self.assertRaises(DatabaseError):                                 # the database refuses on its own (server time), at 72 h 01 min
            self.raw_correction(a, self.rm)
        self.arrived_ago(a, DAY)
        with self.assertRaises(DatabaseError):                                 # ... and at exactly 72 h 00 min 00 s
            self.raw_correction(a, self.rm)
        self.arrived_ago(a, DAY - 60)
        self.raw_correction(a, self.rm)                                        # ... and accepts the same row at 71 h 59 min

    def test_only_the_regional_manager_in_scope_corrects(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        for who in (self.arm, self.insp1, self.insp2, self.ho, self.imi, self.peo):
            with self.subTest(who=who.login_name):
                self.assertEqual(self.correct(n, who=who, description="x (test)").status_code, 403)
        self.assertIn(self.correct(n, who=self.rm_s, description="x (test)").status_code, (403, 404))
        for who in (self.arm, self.insp2):                                     # the database refuses ARM and inspector on its own
            with self.subTest(db=who.login_name), self.assertRaises(DatabaseError):
                self.raw_correction(n, who)
        self.assertEqual(NcWordingCorrection.objects.count(), 0)
        self.assertEqual(self.correct(n, description="Right wording (test)").status_code, 200)

    def test_never_the_raiser_or_the_fsa_staff_recipient(self):
        n = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.rm.pk))["car_number"]
        self.assertEqual(self.correct(n, description="x (test)").json()["reason_code"], "own_car")
        with self.assertRaises(DatabaseError):
            self.raw_correction(n, self.rm)
        raiser = Person.create_with_user("rm-raiser", "rm-raiser (invented)", password=None)
        Assignment.objects.create(person=raiser, role_id="rm", scope_type="province", scope_value="PN")
        Assignment.objects.create(person=raiser, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        from people.models import Device
        dev = Device.objects.create(person=raiser, label="phone rr", token_hash=uuid.uuid4().hex + uuid.uuid4().hex[:32])
        m = self.raise_nc(due_on=self.due, who=raiser, dev=dev)["car_number"]
        self.assertEqual(self.correct(m, who=raiser, description="x (test)").json()["reason_code"], "own_car")

    def test_refusals_in_words_nothing_changed_reason_withdrawn_closed(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.assertEqual(self.correct(n, reason=" ", description="x (test)").json()["reason_code"], "reasons_required")
        self.assertEqual(self.correct(n, description="Invented finding (test)").json()["reason_code"], "nothing_changed")
        self.assertEqual(self.correct(n, level="Severe").json()["reason_code"], "malformed")
        self.assertEqual(self.correct(n, colour="red").json()["reason_code"], "malformed")
        self.withdraw(n, self.rm)
        self.assertEqual(self.correct(n, description="x (test)").json()["reason_code"], "car_withdrawn")
        m = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(m)
        self.reply(m)
        self.review(m, self.arm)
        self.assertEqual(self.correct(m, description="x (test)").json()["reason_code"], "car_closed")


class A9LevelChangeTests(A9Case):
    """One test per row of section 2.5."""

    def test_minor_to_major_needs_the_immediate_action_and_then_a_check_on_site(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.assertEqual(self.correct(n, level="Major").json()["reason_code"], "immediate_action_required")
        with self.assertRaises(DatabaseError):                                 # the database holds it too (CHECK)
            self.raw_correction(n, self.rm, level="Major", imm="  ")
        r = self.correct(n, level="Major", immediate_action="Line stopped and cleaned (test)")
        self.assertEqual((r.status_code, r.json()["level_changed"]), (200, True))
        self.issue(n)
        self.reply(n)
        c = self.car(n)
        self.assertEqual((c["level"], c["status"], c["check_needed"]), ("Major", "awaiting_check", True))
        self.assertEqual(self.review(n, self.arm).json()["reason_code"], "check_required")
        with self.assertRaises(DatabaseError):                                 # the review guard reads the CORRECTED level
            raw_sql("INSERT INTO ledger_ncreview (review_id, nc_id, record_id, message_id, reviewed_by_id, outcome, review_text, round_no,"
                    " accepted_without_check, signature_png, content_hash, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, 'accepted',"
                    " '', 1, false, '\\x00', 'h', now())", (c["nc_id"], self.rid, self.receipt().pk, self.arm.pk))
        self.check(n, True)
        self.assertEqual(self.review(n, self.arm).status_code, 200)

    def test_minor_or_major_to_critical_alerts_once_and_opens_critical(self):
        for start in ("Minor", "Major"):
            with self.subTest(start=start):
                n = self.raise_nc(level=start, due_on=self.due)["car_number"]
                self.assertEqual(self.critical_alerts(n), 0)
                if start == "Minor":
                    self.assertEqual(self.correct(n, level="Critical").json()["reason_code"], "immediate_action_required")
                r = self.correct(n, level="Critical", immediate_action="Line stopped (test)")
                self.assertEqual((r.status_code, r.json()["critical_open"]), (200, True), r.content)
                self.assertEqual(self.critical_alerts(n), 1)
                nc_id = self.car(n)["nc_id"]
                self.assertEqual(list(NcCriticalState.objects.filter(nc_id=nc_id).values_list("state", flat=True)), ["open"])
                self.assertEqual(LineHold.objects.filter(nc_id=nc_id).count(), 0)       # the built hold table is not touched
                self.assertTrue(self.row(n)["critical_open"])
                st = self.state()
                self.assertIn(n, [h["car_number"] for h in st["open_holds"]])           # the Morning report reads the worked-out state
                self.assertEqual(next(h for h in st["open_holds"] if h["car_number"] == n)["hold_id"], None)

    def test_critical_to_major_or_minor_closes_critical_open_with_no_new_alert(self):
        for to in ("Major", "Minor"):
            with self.subTest(to=to):
                n = self.raise_nc(level="Critical", due_on=self.due)["car_number"]
                self.assertEqual(self.critical_alerts(n), 1)
                r = self.correct(n, level=to)
                self.assertEqual((r.status_code, r.json()["critical_open"]), (200, False), r.content)
                nc_id = self.car(n)["nc_id"]
                s = NcCriticalState.objects.get(nc_id=nc_id)
                self.assertEqual((s.state, s.reason), ("closed", "level corrected by the regional manager"))
                self.assertEqual(self.critical_alerts(n), 1)                    # the alert already sent stays sent; none new
                self.assertEqual(LineHold.objects.filter(nc_id=nc_id).count(), 1)
                self.assertNotIn(n, [h["car_number"] for h in self.state()["open_holds"]])
                self.assertFalse(self.row(n)["critical_open"])

    def test_major_to_minor_needs_no_check_and_a_check_already_made_stays(self):
        n = self.raise_nc(level="Major", due_on=self.due)["car_number"]
        self.issue(n)
        self.reply(n)
        self.check(n, False, new_due_on=self.day(9))                          # a round-2 check that stays in the history
        self.reply(n, round_no=2)
        self.assertEqual(self.car(n)["status"], "awaiting_check")
        self.assertEqual(self.correct(n, level="Minor").status_code, 200)
        c = self.car(n)
        self.assertEqual((c["level"], c["status"], c["check_needed"], len(c["checks"])), ("Minor", "awaiting_review", False, 1))
        self.assertEqual(self.review(n, self.arm).status_code, 200)            # Minor: accepted without a check (python and database)

    def test_back_to_critical_a_second_time_makes_no_second_alert(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.correct(n, level="Critical", immediate_action="Stopped (test)")
        self.correct(n, level="Minor")
        r = self.correct(n, level="Critical")
        self.assertEqual((r.status_code, r.json()["critical_open"]), (200, True))
        nc_id = self.car(n)["nc_id"]
        self.assertEqual(self.critical_alerts(n), 1)
        self.assertEqual(list(NcCriticalState.objects.filter(nc_id=nc_id).order_by("recorded_at", "state").values_list("state", flat=True)).count("open"), 2)
        self.assertEqual(LineHold.objects.filter(nc_id=nc_id).count(), 0)

    def test_n2_critical_raised_lowered_raised_again_one_alert_and_the_hold_table_still_one_row(self):
        n = self.raise_nc(level="Critical", due_on=self.due)["car_number"]
        nc_id = self.car(n)["nc_id"]
        self.assertEqual(self.correct(n, level="Major").status_code, 200)
        self.assertFalse(self.row(n)["critical_open"])
        self.assertEqual(self.correct(n, level="Critical").status_code, 200)
        self.assertTrue(self.row(n)["critical_open"])
        self.assertEqual(Alert.objects.filter(alert_type="critical_nc", joined_to__isnull=True).count(), 1)
        self.assertEqual(LineHold.objects.filter(nc_id=nc_id).count(), 1)
        self.assertEqual(NcCriticalState.objects.filter(nc_id=nc_id).count(), 2)
        self.assertIn(n, [h["car_number"] for h in self.state()["open_holds"]])
        # the inspector's release still closes it (the latest event counts), and a release after a lowering changes nothing
        hold = next(h for h in self.state()["open_holds"] if h["car_number"] == n)
        self.assertEqual(self.send("line.release", {"hold_id": hold["hold_id"], "reason": "Dealt with (test)"})[0]["outcome"], "accepted")
        self.assertFalse(self.row(n)["critical_open"])
        self.assertEqual(chain_problems(self.rid), [])

    def test_a_critical_made_by_a_correction_gates_nothing(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.assertEqual(self.correct(n, level="Critical", immediate_action="Stopped (test)").status_code, 200)
        self.assertEqual(self.put("pre.floor", 1, {"answer": "yes"})["outcome"], "accepted")
        self.assertEqual(self.decide("may")["outcome"], "accepted")
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]["outcome"], "accepted")
        self.assertEqual(self.raise_nc(level="Major")["outcome"], "accepted")


class A9WordingTests(A9Case):
    OLD = "Invented finding (test)"
    NEW = "Knife steriliser at 79 C at the cut-up line (corrected, test)"

    def test_after_a_wording_correction_the_prints_show_the_new_wording_and_revision_1(self):
        n = self.raise_nc(due_on=self.due, clause="Reg 75 (invented)")["car_number"]
        self.issue(n)
        self.decide("may")
        self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})
        before = {k: self.state()[k] for k in ("facts_hash", "closed", "out_of_date", "morning_state")}
        r = self.correct(n, description=self.NEW, clause="Reg 76 (invented)", area="Cut-up")
        self.assertEqual((r.status_code, r.json()["revision"]), (200, 1), r.content)
        p = self.print_of(n, self.rm).json()
        v = {x["no"]: x["value"] for x in p["lines"]}
        self.assertEqual((v["CA8"], v["CA4"], p["regulation_quoted"]), (self.NEW, "Cut-up", "Reg 76 (invented)"))
        self.assertTrue(p["marks"][0].startswith("Revision 1. Revised on ") and "by the regional manager. Issued and signed by the inspector on" in p["marks"][0], p["marks"])
        for where, txt in (("print", str(p)), ("external print", str(self.print_of(n, self.rm, external=True).json())),
                           ("register", str(self.row(n))), ("phone state", str(self.car(n))), ("Morning report", str(self.report().json()))):
            with self.subTest(where=where):
                self.assertNotIn(self.OLD, txt)
                self.assertNotIn("Reg 75", txt)
        self.assertIn(self.NEW, str(self.report().json()["non_conformances"]))
        self.assertEqual({k: self.state()[k] for k in before}, before)          # the signed Morning is untouched (R-N6)
        self.assertEqual(chain_problems(self.rid), [])
        self.client.force_login(self.rm.user)                                   # the hidden history: on the managers' ledger view only
        led = self.client.get(f"/api/v1/records/{self.rid}/ledger").json()
        line = next(e["what"] for e in led["events"] if e["event_type"] == "nc_wording_correction")
        self.assertIn(self.OLD, line)
        self.assertIn(self.NEW, line)
        self.assertTrue(led["chain_check"]["ok"])

    def test_the_inspector_is_notified_in_app_and_sees_corrected_by_the_regional_manager(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(n)
        self.correct(n, description=self.NEW, level="Major", immediate_action="Stopped (test)")
        texts = list(Notification.objects.filter(person=self.insp1).values_list("text", flat=True))
        self.assertTrue(any(f"CAR {n} was corrected by the regional manager" in t and "level Minor to Major" in t and "Revision 1" in t
                            for t in texts), texts)
        c = self.car(n)
        self.assertEqual((c["description"], c["level"]), (self.NEW, "Major"))
        self.assertTrue(c["corrected"]["text"].startswith("Corrected by the regional manager on "), c["corrected"])
        self.assertEqual(self.row(n)["N5_note"][:42], "level changed by the regional manager on 2"[:42])

    def test_a_correction_before_the_issue_is_what_the_inspector_signs(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        old_hash = self.car(n)["car_hash"]
        self.correct(n, description=self.NEW)
        self.assertNotEqual(self.car(n)["car_hash"], old_hash)
        self.assertEqual(self.issue(n, car_hash=old_hash)["reason_code"], "car_out_of_date")     # signed on exactly what is shown
        self.assertEqual(self.issue(n)["outcome"], "accepted")
        self.assertEqual(self.print_of(n, self.rm).json()["revision"], None)                     # issued with the new wording: no revision

    def test_an_fsa_staff_car_keeps_its_name_rules_on_the_correction_routes(self):
        n = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))["car_number"]
        self.issue(n, recipient_type="fsa_staff", recipient="inspector")
        r = self.correct(n, description=self.NEW)
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("insp2", r.content.decode())
        self.assertFalse(any("insp2" in t for t in Notification.objects.values_list("text", flat=True)))
        self.assertNotIn("insp2", str(self.row(n, who=self.ho)))
        self.assertNotIn("insp2", str(self.row(n, who=self.arm)))
        self.client.force_login(self.arm.user)
        self.assertNotIn("insp2", str(self.client.get(f"/api/v1/records/{self.rid}/ledger").json()["events"][-3:]))
        self.assertNotIn("insp2", str(Alert.objects.values_list("summary", flat=True)))

    def test_correction_rows_are_append_only_and_chained(self):
        n = self.raise_nc(level="Critical", due_on=self.due)["car_number"]
        self.correct(n, level="Major", description=self.NEW)
        c = NcWordingCorrection.objects.get()
        self.assertEqual((c.correction_no, c.previous["level"], c.previous["description"], c.after_issue), (1, "Critical", self.OLD, False))
        for sql in ("UPDATE ledger_ncwordingcorrection SET level = 'Minor'", "DELETE FROM ledger_ncwordingcorrection",
                    "UPDATE ledger_nccriticalstate SET state = 'open'", "DELETE FROM ledger_nccriticalstate",
                    "TRUNCATE ledger_nccriticalstate CASCADE"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                raw_sql(sql)
        with self.assertRaises(DatabaseError):                 # "Critical open" changes only with a level correction to or from Critical
            raw_sql("INSERT INTO ledger_nccriticalstate (state_id, nc_id, record_id, correction_id, state, reason, recorded_at)"
                    " VALUES (gen_random_uuid(), %s, %s, %s, 'open', 'x', now())", (str(c.nc_id), self.rid, str(c.correction_id)))
        self.assertEqual(NonConformance.objects.get().level, "Critical")        # the built row is never changed (R-N8)
        self.assertEqual(chain_problems(self.rid), [])
