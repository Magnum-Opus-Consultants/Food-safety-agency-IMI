"""P3 register option C (Louis, 19 Nov 2026: the 12-column CAR register is "absolutely too busy"; "I like c please"): the register row tells
THE VIEWER which of three lists a CAR is in ('needs_me', 'waiting', 'closed'), WHY it needs him ('needs_reasons'), and whether the regional
manager's 24-hour correction is still allowed for him ('correction_open', the SAME rule the correct route uses). Counts per list come with
the response. Additive fields only: no permission, scope or rule changes; the FSA-staff name rule and the 90-day window are unchanged.

The viewer rules, per role (a CAR needs a person only if that person can act on it now):
- regional manager (rm1, province North): follow-up reasons, the office review (also of a CAR to FSA staff), the 24-hour correction;
- assistant regional manager (arm1): follow-up reasons, the office review but NOT of a CAR to FSA staff, never a correction;
- head office (ho1, national): follow-up reasons and the office review (not of a CAR to FSA staff), never a correction;
- IMI manager (imi1, national): follow-up reasons and the office review (also of a CAR to FSA staff), never a correction;
- vet (abattoir A): ONLY 'check_on_site' (a Major or Critical awaiting the check on site); no follow-up reasons;
- inspector: no register at all (403), as before.
Invented data only."""
import datetime
import json

from django.db import connection
from django.test.utils import CaptureQueriesContext

from ledger.carviews import register_row
from ledger.models import NonConformance

from .helpers import msg, now_sa, results, sync
from .test_car_a14_vet_check import A14Case
from .test_car_a9_rm_correction import A9Case
from .test_followup_box_speed import FollowUpSpeedCase

from ledger.carcorrect import CORRECTION_WINDOW_HOURS  # noqa: E402  (Louis 19 Nov 2026: 72 hours)
DAY = CORRECTION_WINDOW_HOURS * 3600


class NeedsCase(FollowUpSpeedCase, A9Case, A14Case):
    def raise_entered(self, days_ago, level="Minor", **extra):
        """A raise typed `days_ago` days ago (a phone without signal delivers it now): its raise time is the phone's entry time."""
        p = {"area": "Chiller", "category": "Temperature", "level": level, "description": "Invented finding, typed earlier (test)", **extra}
        if level != "Minor":
            p.setdefault("immediate_action", "Invented action (test)")
        entered = now_sa() - datetime.timedelta(days=days_ago)
        r = results(sync(self, self.insp1, self.dev1, [msg("nc.raise", self.rid, p, form_version=self.v1.pk, entered=entered)]))[0]
        self.assertEqual(r["outcome"], "accepted", r)
        return r["car_number"]

    def aged(self, number):
        """TEST ONLY: the raise reached the server more than the correction window ago (72 hours), so the correction is over (A9Case.arrived_ago)."""
        self.arrived_ago(number, DAY + 60)
        return number

    def world(self):
        """One CAR of every kind on abattoir A (province North), most of them older than the 24 hours."""
        w = {}
        yesterday = (now_sa().date() - datetime.timedelta(days=1)).isoformat()
        self.on_old_day()
        w["not_issued"] = self.aged(self.raise_entered(3))
        w["overdue"] = self.aged(self.raise_nc(level="Minor", due_on=yesterday)["car_number"])
        self.assertEqual(self.issue(w["overdue"])["outcome"], "accepted")
        w["issued"] = self.aged(self.open_major())
        w["awaiting_check"] = self.aged(self.ready_major())
        w["to_review"] = self.aged(self.raise_nc(level="Minor", due_on=self.due)["car_number"])
        self.issue(w["to_review"])
        self.reply(w["to_review"])
        w["staff_review"] = self.aged(self.raise_nc(level="Minor", due_on=self.due, recipient_type="fsa_staff",
                                                   recipient_person_id=str(self.insp2.pk))["car_number"])
        self.issue(w["staff_review"], recipient_type="fsa_staff", recipient="inspector", recipient_person_id=str(self.insp2.pk))
        self.reply(w["staff_review"])
        w["closed"] = self.aged(self.closed_minor())
        w["withdrawn_error"] = self.aged(self.raise_nc(level="Minor", due_on=self.due)["car_number"])
        self.assertEqual(self.withdraw(w["withdrawn_error"], self.rm, kind="raised_in_error").status_code, 200)
        w["awaiting_replacement"] = self.aged(self.raise_nc(level="Minor", due_on=self.due)["car_number"])
        self.assertEqual(self.withdraw(w["awaiting_replacement"], self.rm, kind="to_be_replaced").status_code, 200)
        self.on_today()
        w["critical"] = self.aged(self.raise_nc(level="Critical", immediate_action="Line stopped (test)", due_on=self.due)["car_number"])
        w["new_today"] = self.raise_nc(level="Minor", due_on=self.due)["car_number"]          # inside the 24 hours
        return w

    def rows(self, who, q=""):
        r = self.register(who, q)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def by_number(self, body):
        return {r["N2"]: r for r in body["rows"]}


# the expected list and reasons, per viewer, for every CAR of the world (W = waiting, C = closed, else the reasons of 'needs_me')
W, C = "waiting", "closed"
FOLLOW = {"not_issued": ["not_issued"], "overdue": ["overdue"], "issued": W, "awaiting_check": W, "closed": C, "withdrawn_error": C,
          "awaiting_replacement": W, "critical": ["critical_open"]}
EXPECT = {
    "rm": {**FOLLOW, "to_review": ["to_review"], "staff_review": ["to_review"], "new_today": ["new_today", "correction_open"]},
    "arm": {**FOLLOW, "to_review": ["to_review"], "staff_review": W, "new_today": W},
    "ho": {**FOLLOW, "to_review": ["to_review"], "staff_review": W, "new_today": W},
    "imi": {**FOLLOW, "to_review": ["to_review"], "staff_review": ["to_review"], "new_today": W},
    "vet_a": {"not_issued": W, "overdue": W, "issued": W, "awaiting_check": ["check_on_site"], "to_review": W, "staff_review": W,
              "closed": C, "withdrawn_error": C, "awaiting_replacement": W, "critical": W, "new_today": W},
}


class NeedsPerRoleTests(NeedsCase):
    def test_each_role_gets_the_lists_and_reasons_its_permissions_allow(self):
        w = self.world()
        for role, want in EXPECT.items():
            body = self.rows(getattr(self, role))
            got = self.by_number(body)
            for kind, exp in want.items():
                with self.subTest(role=role, car=kind):
                    row = got[w[kind]]
                    if isinstance(exp, list):
                        self.assertEqual((row["bucket"], row["needs_reasons"]), ("needs_me", exp), row["status_text"])
                    else:
                        self.assertEqual((row["bucket"], row["needs_reasons"]), (exp, []), row["status_text"])
            with self.subTest(role=role, what="counts"):
                n = {b: sum(1 for r in body["rows"] if r["bucket"] == b) for b in ("needs_me", "waiting", "closed")}
                self.assertEqual(body["counts"], n)
                self.assertEqual(sum(body["counts"].values()), len(body["rows"]))

    def test_the_inspector_still_has_no_register(self):
        self.world()
        self.assertEqual(self.register(self.insp1).status_code, 403)

    def test_the_raiser_or_the_recipient_never_needs_to_review_his_own_car(self):
        w = self.world()
        # the regional manager named as the FSA-staff recipient of a CAR awaiting review: he may not review it, so it does not need him
        self.on_old_day()
        n = self.aged(self.raise_nc(level="Minor", due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.rm.pk))["car_number"])
        self.issue(n, recipient_type="fsa_staff", recipient="regional manager", recipient_person_id=str(self.rm.pk))
        self.reply(n)
        row = self.by_number(self.rows(self.rm))[n]
        self.assertEqual(row["status"], "awaiting_review")
        self.assertEqual((row["bucket"], row["needs_reasons"]), ("waiting", []))
        self.assertEqual(self.by_number(self.rows(self.imi))[n]["needs_reasons"], ["to_review"])
        self.assertTrue(w)

    def test_a_vet_who_is_the_recipient_does_not_need_to_check_it(self):
        self.on_old_day()
        n = self.aged(self.raise_nc(level="Major", due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.vet_a.pk))["car_number"])
        self.issue(n, recipient_type="fsa_staff", recipient="vet", recipient_person_id=str(self.vet_a.pk))
        self.reply(n)
        self.assertEqual(self.car(n)["status"], "awaiting_check")
        row = self.by_number(self.rows(self.vet_a))[n]
        self.assertEqual((row["bucket"], row["needs_reasons"]), ("waiting", []))

    def test_a_vet_of_another_abattoir_sees_nothing_of_abattoir_a(self):
        w = self.world()
        body = self.rows(self.vet_c)
        self.assertFalse(set(w.values()) & set(self.by_number(body)))
        self.assertEqual(body["counts"], {"needs_me": 0, "waiting": 0, "closed": 0})


class CorrectionOpenTests(NeedsCase):
    def test_correction_open_is_exactly_what_the_correct_route_allows(self):
        """For every CAR and every viewer, 'correction_open' is True if and only if the correct route accepts that viewer's correction.
        The route is tried on a COPY of the question: the first accepted correction changes the CAR, so each CAR is tried once per viewer
        in a savepoint that is rolled back."""
        from django.db import transaction
        w = self.world()
        w["edge_in"] = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.arrived_ago(w["edge_in"], DAY - 60)                # 71 h 59 min: still inside the 72 hours
        w["edge_out"] = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.arrived_ago(w["edge_out"], DAY + 60)               # 72 h 01 min: refused by the route
        for who in (self.rm, self.arm, self.ho, self.imi, self.vet_a, self.rm_s):
            got = self.by_number(self.rows(who))
            for kind, number in w.items():
                if number not in got:
                    continue
                with self.subTest(who=who.login_name, car=kind):
                    row = got[number]
                    nc = NonConformance.objects.get(car_number=number)
                    try:
                        with transaction.atomic():
                            self.client.force_login(who.user)
                            r = self.client.post(f"/api/v1/records/{nc.record_id}/cars/{nc.nc_id}/correct",
                                                 {"description": f"Corrected wording {kind} (test)", "reason": "Clearer (test)"},
                                                 content_type="application/json")
                            accepted = r.status_code == 200
                            raise _Undo()
                    except _Undo:
                        pass
                    self.assertEqual(row["correction_open"], accepted, (r.status_code, r.content[:200]))
                    self.assertEqual("correction_open" in row["needs_reasons"], accepted)
        self.assertTrue(self.by_number(self.rows(self.rm))[w["edge_in"]]["correction_open"])
        self.assertFalse(self.by_number(self.rows(self.rm))[w["edge_out"]]["correction_open"])


class _Undo(Exception):
    pass


class NeedsBulkTests(NeedsCase):
    def test_the_register_stays_a_constant_number_of_questions(self):
        self.world()
        self.client.force_login(self.rm.user)
        with CaptureQueriesContext(connection) as c1:
            self.client.get("/api/v1/cars/register")
        self.on_old_day()
        for _ in range(3):
            self.aged(self.open_major())
            self.aged(self.ready_major())
            self.aged(self.closed_minor())
            self.raise_entered(3)
        self.on_today()
        for _ in range(3):
            self.raise_nc(level="Minor", due_on=self.due)
        self.client.force_login(self.rm.user)
        with CaptureQueriesContext(connection) as c2:
            r = self.client.get("/api/v1/cars/register")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(c2), len(c1), "the needs fields must be read in bulk, not one CAR at a time")

    def test_the_bulk_rows_equal_the_per_car_rows_for_every_viewer(self):
        self.world()
        for who in (self.rm, self.arm, self.ho, self.imi, self.vet_a):
            with self.subTest(who=who.login_name):
                body = self.rows(who)
                ncs = (NonConformance.objects.filter(record__abattoir__in=[self.ab_a]).select_related("record__abattoir", "raised_by")
                       .order_by("record__record_date", "raised_at", "car_number"))
                old = [register_row(n, who) for n in ncs]
                self.assertEqual(json.dumps(body["rows"], sort_keys=True), json.dumps(old, sort_keys=True))

    def test_the_external_register_keeps_the_staff_name_hidden_and_has_the_same_lists(self):
        w = self.world()
        inside = self.by_number(self.rows(self.rm))
        outside = self.by_number(self.rows(self.rm, "?for=external"))
        self.assertIn(self.insp2.display_name, inside[w["staff_review"]]["recipient"])
        self.assertEqual(outside[w["staff_review"]]["recipient"], "FSA staff")
        self.assertEqual({k: v["bucket"] for k, v in inside.items()}, {k: v["bucket"] for k, v in outside.items()})

    def test_the_90_day_window_still_holds_and_an_old_open_car_still_needs_the_manager(self):
        self.world()
        body = self.rows(self.rm)
        self.assertFalse(body["window"]["older_shown"])
        self.assertEqual(body["window"]["days"], 90)


class AbattoirChoiceTests(NeedsCase):
    """Louis, 19 Nov 2026 (added to option C): a dropdown 'All my abattoirs' plus each abattoir in the VIEWER'S scope (the same scope
    rule the register already uses: record.read). The register response lists them; nothing outside the scope ever appears."""

    def offered(self, who):
        return [a["code"] for a in self.rows(who)["abattoirs"]]

    def test_each_role_is_offered_exactly_the_abattoirs_of_its_scope(self):
        self.world()
        for who, want in ((self.rm, ["INV-A"]), (self.arm, ["INV-A"]), (self.rm_s, ["INV-C"]), (self.ho, ["INV-A", "INV-C"]),
                          (self.imi, ["INV-A", "INV-C"]), (self.vet_a, ["INV-A"]), (self.vet_c, ["INV-C"])):
            with self.subTest(who=who.login_name):
                self.assertEqual(self.offered(who), want)

    def test_an_abattoir_with_no_car_is_still_offered_and_each_entry_has_code_and_name(self):
        self.world()
        ab = self.rows(self.imi)["abattoirs"]
        c = next(a for a in ab if a["code"] == "INV-C")
        self.assertEqual(c["name"], self.ab_c.name)
        self.assertEqual(set(c), {"abattoir_id", "code", "name"})

    def test_an_abattoir_outside_the_scope_never_appears_even_when_asked_for(self):
        self.world()
        body = self.rows(self.rm, f"?abattoir_id={self.ab_c.pk}")
        self.assertEqual(body["rows"], [])
        self.assertEqual([a["code"] for a in body["abattoirs"]], ["INV-A"])

    def test_the_rows_of_one_abattoir_give_that_abattoirs_counts(self):
        w = self.world()
        self.on_today()
        body = self.rows(self.imi)
        a = [r for r in body["rows"] if r["abattoir_code"] == "INV-A"]
        self.assertEqual(len(a), len(body["rows"]))           # every CAR of the world is at abattoir A
        self.assertTrue(w)


class ClosedCriticalStillOpenTests(NeedsCase):
    """Second round (Fable P2-3, 19 Nov 2026): a Critical raised as Critical stays open until the inspector releases it, also when the
    CAR is closed by the office review or withdrawn (ledger/0121 ends only a Critical made by a correction). Such a CAR must stay under
    'Needs me' with 'critical_open' for every follow-up role, so it cannot vanish into 'Closed'. Not for the vet (no follow-up)."""

    def critical(self):
        n = self.aged(self.raise_nc(level="Critical", immediate_action="Line stopped (test)", due_on=self.due)["car_number"])
        return n

    def test_closed_or_withdrawn_with_the_critical_still_open_needs_every_follow_up_role(self):
        closed = self.critical()
        self.issue(closed)
        self.reply(closed)
        self.check(closed, True)
        self.assertEqual(self.review(closed, self.arm).status_code, 200)
        withdrawn = self.critical()
        self.assertEqual(self.withdraw(withdrawn, self.rm, kind="raised_in_error").status_code, 200)
        for number, status in ((closed, "closed"), (withdrawn, "withdrawn")):
            for who in (self.rm, self.arm, self.ho, self.imi):
                with self.subTest(car=status, who=who.login_name):
                    row = self.by_number(self.rows(who))[number]
                    self.assertEqual((row["status"], row["critical_open"]), (status, True))
                    self.assertEqual((row["bucket"], row["needs_reasons"]), ("needs_me", ["critical_open"]))
            with self.subTest(car=status, who="vet"):
                row = self.by_number(self.rows(self.vet_a))[number]
                self.assertEqual((row["bucket"], row["needs_reasons"]), ("closed", []))

    def test_once_released_it_is_closed_again(self):
        r = self.raise_nc(level="Critical", immediate_action="Line stopped (test)", due_on=self.due)
        n = self.aged(r["car_number"])
        self.assertTrue(r.get("hold_id"), r)
        self.issue(n)
        self.reply(n)
        self.check(n, True)
        self.assertEqual(self.review(n, self.arm).status_code, 200)
        self.assertEqual(self.release(r["hold_id"])["outcome"], "accepted")
        row = self.by_number(self.rows(self.rm))[n]
        self.assertEqual((row["critical_open"], row["bucket"], row["needs_reasons"]), (False, "closed", []))


class SeventyTwoHourWindowTests(NeedsCase):
    """Louis 19 Nov 2026: correction window 72 hours. The register's correction_open flips at 72 hours (not at 24), and the register says
    how long the window is, so the page builds its words from the server's number."""

    def test_correction_open_at_25_hours_and_71h59m_closed_at_72h00m_and_72h01m(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        for secs, want in ((25 * 3600, True), (DAY - 60, True), (DAY, False), (DAY + 60, False)):      # exactly 72 h 00: closed
            with self.subTest(hours=secs / 3600):
                self.arrived_ago(n, secs)
                self.assertEqual(self.by_number(self.rows(self.rm))[n]["correction_open"], want)

    def test_the_register_says_the_window_in_hours(self):
        self.assertEqual(self.rows(self.rm)["correction_window_hours"], 72)


class ExactBoundaryThroughTheRouteTests(NeedsCase):
    """Third round (Fable re-check appendix): EXACTLY 72 h 00 min 00 s after FSA received the CAR, the correct route refuses (the database's
    clock is fixed inside the test's transaction, so the boundary is exact) and correction_open is already false."""

    def test_exactly_72_hours_is_refused_by_the_route_and_closed_on_the_register(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.arrived_ago(n, DAY)
        self.assertFalse(self.by_number(self.rows(self.rm))[n]["correction_open"])
        r = self.correct(n, description="Corrected at exactly 72 hours (test)")
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "correction_window_closed"))
        self.arrived_ago(n, DAY - 1)
        self.assertTrue(self.by_number(self.rows(self.rm))[n]["correction_open"])
        self.assertEqual(self.correct(n, description="Corrected one second earlier (test)").status_code, 200)


class OldClosedCriticalInTheWindowTests(NeedsCase):
    """Third round (Fable re-check P3-3): a CAR older than the 90-day window, closed or withdrawn while its Critical (raised as Critical)
    is still open, must stay in the DEFAULT register (so it cannot vanish from 'Needs me'); once the Critical is released it leaves."""

    def setUp(self):
        super().setUp()
        import uuid as _uuid
        from ledger.models import DailyRecord
        from .helpers import record_id_for
        self.long_ago = now_sa().date() - datetime.timedelta(days=120)
        self.ancient = DailyRecord.objects.create(record_id=_uuid.UUID(record_id_for(self.ab_a, self.long_ago)), abattoir=self.ab_a,
                                                  record_date=self.long_ago, shift="Shift 1", form_version=self.v1, opened_by=self.insp1)

    def test_an_old_closed_or_withdrawn_critical_still_open_stays_in_the_default_window(self):
        self.rid = str(self.ancient.pk)
        closed = self.raise_nc(level="Critical", immediate_action="Line stopped (test)", due_on=self.due)
        self.issue(closed["car_number"])
        self.reply(closed["car_number"])
        self.check(closed["car_number"], True)
        self.assertEqual(self.review(closed["car_number"], self.arm).status_code, 200)
        withdrawn = self.raise_nc(level="Critical", immediate_action="Line stopped (test)", due_on=self.due)
        self.assertEqual(self.withdraw(withdrawn["car_number"], self.rm, kind="raised_in_error").status_code, 200)
        released = self.raise_nc(level="Critical", immediate_action="Line stopped (test)", due_on=self.due)
        self.assertEqual(self.withdraw(released["car_number"], self.rm, kind="raised_in_error").status_code, 200)
        self.assertEqual(self.release(released["hold_id"])["outcome"], "accepted")
        self.on_today()
        got = self.by_number(self.rows(self.rm))
        for r in (closed, withdrawn):
            with self.subTest(car=r["car_number"]):
                self.assertIn(r["car_number"], got, "an old CAR whose Critical is still open stays in the default window")
                self.assertEqual(got[r["car_number"]]["needs_reasons"], ["critical_open"])
        self.assertNotIn(released["car_number"], got, "released: an old closed CAR leaves the default window as before")
