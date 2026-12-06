"""Fable review part 2 (18 Nov 2026), P3-2; Louis, 18 Nov 2026 ("go with your recommendation on both"): a Critical made by the regional
manager's 24-hour correction has no built hold, so the inspector cannot release it and "Critical open" stayed for good, also after the CAR
was closed or withdrawn. Now: when the CAR is CLOSED (accepted, or closed without reply) or WITHDRAWN, the database writes ONE more chained
row (`ledger_nccriticalend`, its own table: R-N8) in the same step, and "Critical open" ends everywhere it is shown.

Binding: it gates NOTHING and sends NO extra alert; a close or withdrawal is never refused because a Critical is open; append-only;
the built hold table still holds exactly one row per raised Critical; a Critical RAISED at the raise and never corrected keeps part 1's
behaviour (the inspector's release ends it; the close does not); the signed Morning is untouched; the FSA-staff name rules hold.
Invented data only.

The behaviour assertions come BEFORE any read of the new table, so on the old code these tests fail on the behaviour itself."""
from django.db import DatabaseError

from alerts.models import Alert
from ledger.models import LineHold, LineRelease, NcCriticalState

from .helpers import raw_sql
from .test_car_a1_raise_details import chain_problems
from .test_car_a3_issue_and_prints import SIG
from .test_car_a9_rm_correction import A9Case

IMM = "Line stopped (test)"


class P32Case(A9Case):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.decide("may")["outcome"], "accepted")          # the Morning report page needs a decision

    def ends(self, number):
        """The end rows of this CAR (raw SQL, so the module still loads on the old code)."""
        return raw_sql("SELECT cause, reason FROM ledger_nccriticalend WHERE nc_id = %s", [self.car(number)["nc_id"]])

    def shows_critical_open(self, number):
        """Every place the server shows "Critical open" for this CAR: the register row, the phone's CAR card, the day's open holds (the
        phone's day card and the closed-Morning list), the Morning report page and the manager's 'Criticals open' count."""
        day = self.state()["record_date"]                                       # (state() signs in the inspector: read it first)
        self.client.force_login(self.rm.user)
        today = next(x for x in self.client.get(f"/api/v1/manager/today?date={day}").json()["records"] if x["record_id"] == self.rid)
        n = number
        return {"register": self.row(n)["critical_open"], "phone_car": self.car(n)["critical_open"],
                "day_holds": n in [h["car_number"] for h in self.state()["open_holds"]],
                "report": n in [h["car_number"] for h in self.report().json()["open_holds"]],
                "manager_count": today["open_holds"]}

    def made_critical(self, start="Minor", **raise_extra):
        n = self.raise_nc(level=start, due_on=self.due, **raise_extra)["car_number"]
        r = self.correct(n, level="Critical", immediate_action=IMM)
        self.assertEqual((r.status_code, r.json()["critical_open"]), (200, True), r.content)
        return n

    def all_open(self):
        return {"register": True, "phone_car": True, "day_holds": True, "report": True, "manager_count": 1}

    def all_ended(self):
        return {"register": False, "phone_car": False, "day_holds": False, "report": False, "manager_count": 0}


class P32EndsTests(P32Case):
    def test_accepted_and_closed_ends_a_critical_made_by_the_correction_everywhere_no_alert_morning_untouched(self):
        n = self.made_critical("Minor")
        self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})
        before = {k: self.state()[k] for k in ("facts_hash", "closed", "out_of_date", "morning_state")}
        self.issue(n)
        self.reply(n)
        self.check(n, True)
        self.assertEqual(self.shows_critical_open(n), self.all_open())
        alerts = Alert.objects.count()
        r = self.review(n, self.arm)                                           # never refused because the Critical is open
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.car(n)["status"], "closed")
        self.assertEqual(self.shows_critical_open(n), self.all_ended())
        self.assertEqual(Alert.objects.count(), alerts)                        # no extra alert
        self.assertEqual(self.critical_alerts(n), 1)
        self.assertEqual({k: self.state()[k] for k in before}, before)        # the signed Morning is untouched
        self.assertEqual(self.ends(n), [("accepted", "the CAR was closed (accepted)")])
        self.assertEqual(LineHold.objects.filter(nc_id=self.car(n)["nc_id"]).count(), 0)
        self.assertEqual(chain_problems(self.rid), [])

    def test_closed_without_reply_ends_it(self):
        n = self.made_critical("Major")
        self.issue(n, recipient_type="supplier", recipient="Invented Feed Co")
        alerts = Alert.objects.count()
        r = self.review(n, self.ho, outcome="closed_no_reply", text="Supplier closed down (test)")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.shows_critical_open(n), self.all_ended())
        self.assertEqual(Alert.objects.count(), alerts)
        self.assertEqual(self.ends(n), [("closed_no_reply", "the CAR was closed without reply")])

    def test_withdrawn_ends_it_before_and_after_the_issue(self):
        for issued in (False, True):
            with self.subTest(issued=issued):
                n = self.made_critical("Minor")
                if issued:
                    self.issue(n)
                alerts = Alert.objects.count()
                self.assertEqual(self.withdraw(n, self.rm, kind="raised_in_error").status_code, 200)
                self.assertEqual(self.shows_critical_open(n), self.all_ended())
                self.assertEqual(Alert.objects.count(), alerts)
                self.assertEqual(self.ends(n), [("withdrawn", "the CAR was withdrawn")])

    def test_raised_critical_lowered_raised_again_then_closed_ends_it_and_the_hold_table_still_holds_one_row(self):
        n = self.raise_nc(level="Critical", due_on=self.due)["car_number"]
        nc_id = self.car(n)["nc_id"]
        self.assertEqual(self.correct(n, level="Major").status_code, 200)
        self.assertEqual(self.correct(n, level="Critical").status_code, 200)
        self.assertTrue(self.row(n)["critical_open"])
        self.issue(n)
        self.reply(n)
        self.check(n, True)
        self.assertEqual(self.review(n, self.arm).status_code, 200)
        self.assertEqual(self.shows_critical_open(n), self.all_ended())
        self.assertEqual(Alert.objects.filter(alert_type="critical_nc", joined_to__isnull=True).count(), 1)   # one alert in all
        self.assertEqual(LineHold.objects.filter(nc_id=nc_id).count(), 1)                                     # the built hold: one row
        self.assertEqual(LineRelease.objects.count(), 0)                                                     # nothing written in it
        self.assertEqual(NcCriticalState.objects.filter(nc_id=nc_id).count(), 2)
        self.assertEqual(self.ends(n), [("accepted", "the CAR was closed (accepted)")])
        self.assertEqual(chain_problems(self.rid), [])

    def test_closed_then_withdrawn_writes_it_once(self):
        n = self.made_critical("Minor")
        self.issue(n)
        self.reply(n)
        self.check(n, True)
        self.assertEqual(self.review(n, self.arm).status_code, 200)
        self.assertFalse(self.row(n)["critical_open"])
        self.assertEqual(self.withdraw(n, self.rm).status_code, 200)          # possible at any status, also after the close
        self.assertFalse(self.row(n)["critical_open"])
        self.assertEqual(self.ends(n), [("accepted", "the CAR was closed (accepted)")])
        self.assertEqual(chain_problems(self.rid), [])


class P32KeptSeparateTests(P32Case):
    def test_a_critical_raised_at_the_raise_and_never_corrected_keeps_part_1_behaviour(self):
        n = self.raise_nc(level="Critical", due_on=self.due)["car_number"]
        nc_id = self.car(n)["nc_id"]
        self.issue(n)
        self.reply(n)
        self.check(n, True)
        self.assertEqual(self.review(n, self.arm).status_code, 200)
        self.assertTrue(self.row(n)["critical_open"])                          # as before: the inspector's release ends it, not the close
        hold = next(h for h in self.state()["open_holds"] if h["car_number"] == n)
        self.assertEqual(self.send("line.release", {"hold_id": hold["hold_id"], "reason": "Dealt with (test)"})[0]["outcome"], "accepted")
        self.assertFalse(self.row(n)["critical_open"])
        self.assertEqual(LineHold.objects.filter(nc_id=nc_id).count(), 1)
        self.assertEqual(self.ends(n), [])
        self.assertEqual(self.critical_alerts(n), 1)

    def test_a_car_that_is_not_critical_at_the_end_gets_no_end_row(self):
        n = self.made_critical("Minor")
        self.assertEqual(self.correct(n, level="Minor").status_code, 200)     # lowered again: already closed by the correction
        self.issue(n)
        self.reply(n)
        self.assertEqual(self.review(n, self.arm).status_code, 200)
        self.assertEqual(self.withdraw(n, self.rm).status_code, 200)
        self.assertFalse(self.row(n)["critical_open"])
        self.assertEqual(self.ends(n), [])

    def test_an_open_critical_made_by_correction_still_gates_nothing_on_a_later_day_action(self):
        n = self.made_critical("Minor")
        self.assertEqual(self.withdraw(n, self.rm).status_code, 200)
        self.assertEqual(self.send("morning.close", {"signature_png": SIG, "facts_hash": self.state()["facts_hash"]})[0]["outcome"], "accepted")
        self.assertEqual(self.raise_nc(level="Major")["outcome"], "accepted")


class P32DatabaseTests(P32Case):
    def raw_end(self, number, cause="accepted"):
        c = self.car(number)
        raw_sql("INSERT INTO ledger_nccriticalend (end_id, nc_id, record_id, cause, reason, recorded_at)"
                " VALUES (gen_random_uuid(), %s, %s, %s, 'x', now())", (c["nc_id"], self.rid, cause))

    def test_the_database_writes_it_only_in_the_end_state_and_only_once(self):
        n = self.made_critical("Minor")
        for cause in ("accepted", "closed_no_reply", "withdrawn"):             # the CAR is open: refused whatever the cause
            with self.subTest(open_car=cause), self.assertRaises(DatabaseError):
                self.raw_end(n, cause)
        self.issue(n)
        self.reply(n)
        self.check(n, True)
        self.assertEqual(self.review(n, self.arm).status_code, 200)
        self.assertEqual(len(self.ends(n)), 1)
        for cause in ("accepted", "withdrawn"):                                 # a second one is refused (once per non-conformance)
            with self.subTest(second=cause), self.assertRaises(DatabaseError):
                self.raw_end(n, cause)
        m = self.raise_nc(level="Major", due_on=self.due)["car_number"]          # never Critical: refused even when withdrawn
        self.withdraw(m, self.rm)
        with self.assertRaises(DatabaseError):
            self.raw_end(m, "withdrawn")
        k = self.raise_nc(level="Critical", due_on=self.due)["car_number"]       # the built hold's Critical is not ended by this table
        self.withdraw(k, self.rm)
        with self.assertRaises(DatabaseError):
            self.raw_end(k, "withdrawn")
        self.assertEqual((len(self.ends(m)), len(self.ends(k))), (0, 0))

    def test_append_only_and_chained(self):
        n = self.made_critical("Minor")
        self.withdraw(n, self.rm)
        for sql in ("UPDATE ledger_nccriticalend SET cause = 'accepted'", "DELETE FROM ledger_nccriticalend",
                    "TRUNCATE ledger_nccriticalend CASCADE"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                raw_sql(sql)
        end_id = raw_sql("SELECT end_id FROM ledger_nccriticalend")[0][0]
        self.assertEqual(raw_sql("SELECT count(*) FROM ledger_ledgerevent WHERE event_type = 'nc_critical_end' AND ref_id = %s AND record_id = %s",
                                 [end_id, self.rid]), [(1,)])
        self.assertEqual(chain_problems(self.rid), [])


class P32ViewsTests(P32Case):
    def test_the_ledger_view_shows_the_end_and_an_fsa_staff_car_keeps_its_name_rules(self):
        n = self.made_critical("Minor", recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))
        self.issue(n, recipient_type="fsa_staff", recipient="inspector", recipient_person_id=str(self.insp2.pk))
        self.assertEqual(self.withdraw(n, self.rm).status_code, 200)
        self.assertFalse(self.row(n)["critical_open"])
        for who in (self.arm, self.ho):
            with self.subTest(who=who.login_name):
                self.client.force_login(who.user)
                led = self.client.get(f"/api/v1/records/{self.rid}/ledger").json()
                line = next(e["what"] for e in led["events"] if e["event_type"] == "nc_critical_end")
                self.assertEqual(line, f"CAR {n}: Critical open ended (the CAR was withdrawn)")
                self.assertNotIn("insp2", str(led["events"]))
                self.assertNotIn("insp2", str(self.row(n, who=who)))
                self.assertTrue(led["chain_check"]["ok"])
        self.assertNotIn("insp2", str(Alert.objects.values_list("summary", flat=True)))
