"""Batch A part 1, Follow-up box speed (17 Nov 2026, Mac): a technical fix, NOT a product change.

The box (A5, addendum 11 2.7) lists this abattoir's CARs of EARLIER days that still need following up: status raised (not issued),
issued, awaiting the check, awaiting the review, plus a CAR withdrawn "to be replaced" that has no replacement yet ("awaiting replacement").
Closed CARs and other withdrawn CARs are never shown. Before this fix the box read EVERY earlier CAR of the abattoir, closed ones too, at
about 9 database questions per CAR (1 225 questions for 136 CARs on the development database), so the day's own picture got slower with
every CAR ever raised. The rule is unchanged; these tests prove (1) the number of database questions does not grow with closed or
withdrawn CARs, nor with open ones, and (2) the box's content is identical to the old code path for a mix of every kind of CAR.
Invented data only."""
import datetime
import json
import uuid

from django.db import connection
from django.test.utils import CaptureQueriesContext

from ledger import car
from ledger.carviews import FOLLOW_UP_EXTRA, FOLLOW_UP_STATUSES, base_status, follow_up_lines
from ledger.models import DailyRecord, NonConformance

from .helpers import now_sa, record_id_for
from .test_car_a3_issue_and_prints import SIG
from .test_car_a8_review_and_close import A8Case


def old_follow_up_lines(rec, now=None):
    """The code path of the box BEFORE the speed fix (batch A head 5a084d2, ledger/carviews.py), kept here word for word as the
    reference: every earlier CAR, its status worked out one by one."""
    out = []
    ncs = (NonConformance.objects.filter(record__abattoir_id=rec.abattoir_id, record__record_date__lt=rec.record_date)
           .select_related("record").order_by("record__record_date", "raised_at"))
    for nc in ncs:
        st = base_status(nc, now)
        if st["status"] not in FOLLOW_UP_STATUSES and not any(fn(nc, st) for fn in FOLLOW_UP_EXTRA):
            continue
        rtype, pid = car.recipient_type_of(nc)
        reply = car.counting_reply(nc, st["round_no"]) if st["round_no"] else None
        out.append({"nc_id": str(nc.nc_id), "record_id": str(nc.record_id), "record_date": nc.record.record_date.isoformat(),
                    "car_number": nc.car_number, "level": nc.level, "area": nc.area, "description": nc.description,
                    "recipient_type": rtype, "recipient_type_label": car.RECIPIENT_LABELS[rtype], "status": st["status"],
                    "status_text": st["status_text"], "flags": st["flags"], "flag_texts": st["flag_texts"], "days_overdue": st["days_overdue"],
                    # CHANGED ON PURPOSE (17 Nov 2026, A15 walk 6 fix): a not-issued CAR's line carries the date its issue will carry (was: None).
                    "due_on": st["due_on"] or ((lambda d: d.isoformat() if d else None)(car.pre_issue_due(nc)) if st["status"] == "raised" else None),
                    "round_no": st["round_no"] or 1, "car_hash": car.car_hash(nc),
                    "mark": car.MARK.format(car.RECIPIENT_LABELS[rtype]) if reply else None, "issued": st["round_no"] is not None,
                    # CHANGED ON PURPOSE (17 Nov 2026, Fable review P2-4): the line shows every line its issue signature covers.
                    "immediate_action": nc.immediate_action, "clause": car.car_fixed_lines(nc)["clause"],
                    "observed_on": car.car_fixed_lines(nc)["observed_on"],
                    # CHANGED ON PURPOSE (19 Nov 2026, fix batch 4 item 4): THAT the FSA-staff CAR is linked to a person (never who)
                    "recipient_linked": rtype == "fsa_staff" and pid is not None})
    return out


class FollowUpSpeedCase(A8Case):
    def setUp(self):
        super().setUp()
        self.y = now_sa().date() - datetime.timedelta(days=3)
        self.old = DailyRecord.objects.create(record_id=uuid.UUID(record_id_for(self.ab_a, self.y)), abattoir=self.ab_a, record_date=self.y,
                                              shift="Shift 1", form_version=self.v1, opened_by=self.insp1)
        self.today_rid = self.rid
        self.today_rec = DailyRecord.objects.select_related("abattoir").get(pk=self.rid)

    def on_old_day(self):
        self.rid = str(self.old.pk)

    def on_today(self):
        self.rid = self.today_rid

    def closed_minor(self):
        n = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.assertEqual(self.issue(n)["outcome"], "accepted")
        self.assertEqual(self.reply(n)["outcome"], "accepted")
        self.assertEqual(self.review(n, self.arm).status_code, 200)
        return n

    def open_major(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        self.assertEqual(self.issue(n)["outcome"], "accepted")
        return n

    def box_queries(self, now=None):
        rec = DailyRecord.objects.select_related("abattoir").get(pk=self.today_rid)
        with CaptureQueriesContext(connection) as q:
            lines = follow_up_lines(rec, now)
        return len(q), lines, [x["sql"] for x in q.captured_queries]


class FollowUpQueryCountTests(FollowUpSpeedCase):
    def test_closed_and_withdrawn_cars_cost_no_database_questions(self):
        self.on_old_day()
        open_n = self.open_major()
        for _ in range(2):
            self.closed_minor()
        self.on_today()
        q2, lines2, _ = self.box_queries()
        self.on_old_day()
        for _ in range(6):
            self.closed_minor()
        w = self.raise_nc(due_on=self.due)["car_number"]
        self.assertEqual(self.withdraw(w, self.rm, kind="raised_in_error").status_code, 200)
        self.on_today()
        q8, lines8, _ = self.box_queries()
        self.assertEqual([c["car_number"] for c in lines2], [open_n])
        self.assertEqual([c["car_number"] for c in lines8], [open_n])
        self.assertEqual(q8, q2, "a closed or withdrawn CAR must cost no database question in the Follow-up box")

    def test_open_cars_are_loaded_in_bulk_a_small_constant_number_of_questions(self):
        self.on_old_day()
        self.open_major()
        self.on_today()
        q1, lines1, _ = self.box_queries()
        self.on_old_day()
        for _ in range(5):
            self.open_major()
        self.raise_nc(due_on=self.due)                       # raised, not issued
        self.on_today()
        q7, lines7, sqls = self.box_queries()
        self.assertEqual((len(lines1), len(lines7)), (1, 7))
        self.assertEqual(q7, q1, "the open CARs' rows must be loaded in bulk, not one CAR at a time")
        self.assertLessEqual(q7, 15)
        self.assertTrue(all(s.lstrip().upper().startswith("SELECT") for s in sqls), "the box only reads, it never writes")


class FollowUpSameContentTests(FollowUpSpeedCase):
    def build_mix(self):
        """Every kind of earlier CAR, raised on the earlier day record of the same abattoir. Returns {name: car number}."""
        self.on_old_day()
        m = {}
        m["raised_not_issued"] = self.raise_nc(due_on=self.due)["car_number"]
        m["issued_overdue"] = self.raise_nc(due_on=(self.y - datetime.timedelta(days=1)).isoformat())["car_number"]
        self.assertEqual(self.issue(m["issued_overdue"])["outcome"], "accepted")
        m["awaiting_check"] = self.ready_major()
        m["awaiting_review_minor"] = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(m["awaiting_review_minor"])
        self.reply(m["awaiting_review_minor"], corrected_on=self.day(3))                  # flagged "date to be checked"
        m["awaiting_review_checked"] = self.ready_major()
        self.check(m["awaiting_review_checked"], True)
        m["round2_not_effective"] = self.ready_major()
        self.check(m["round2_not_effective"], False, new_due_on=self.day(5))
        self.reply(m["round2_not_effective"], round_no=1)                                 # typed for an earlier round: late arrival
        m["round2_returned"] = self.raise_nc(level="Minor", due_on=self.due)["car_number"]
        self.issue(m["round2_returned"])
        self.reply(m["round2_returned"])
        self.assertEqual(self.review(m["round2_returned"], self.rm, outcome="returned", text="Not enough (test)",
                                     new_due_on=self.day(-1)).status_code, 200)
        m["due_changed"] = self.open_major()
        c = self.car(m["due_changed"])
        self.client.force_login(self.arm.user)
        self.assertEqual(self.client.post(f"/api/v1/records/{c['record_id']}/cars/{c['nc_id']}/due-change",
                                          {"due_on": self.day(21), "reason": "More time (test)"}, content_type="application/json").status_code, 200)
        m["fsa_staff"] = self.raise_nc(due_on=self.due, recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk),
                                       recipient="inspector")["car_number"]
        self.issue(m["fsa_staff"], recipient_type="fsa_staff", recipient="inspector", recipient_person_id=str(self.insp2.pk))
        self.send("nc.receipt", {"nc_id": self.car(m["fsa_staff"])["nc_id"], "received_by": "inspector", "received_on": self.day(4),
                                 "signed_on_paper": True})
        m["closed_accepted"] = self.closed_minor()
        m["closed_no_reply"] = self.open_major()
        self.assertEqual(self.review(m["closed_no_reply"], self.ho, outcome="closed_no_reply", text="Gone (test)").status_code, 200)
        m["withdrawn_in_error"] = self.raise_nc(due_on=self.due)["car_number"]
        self.assertEqual(self.withdraw(m["withdrawn_in_error"], self.rm, kind="raised_in_error").status_code, 200)
        m["withdrawn_awaiting"] = self.open_major()
        self.assertEqual(self.withdraw(m["withdrawn_awaiting"], self.rm).status_code, 200)
        m["withdrawn_replaced"] = self.open_major()
        self.assertEqual(self.withdraw(m["withdrawn_replaced"], self.rm).status_code, 200)
        m["replacement"] = self.raise_nc(due_on=self.due, replaces_car_ref=m["withdrawn_replaced"])["car_number"]
        m["closed_then_withdrawn"] = self.closed_minor()
        self.assertEqual(self.withdraw(m["closed_then_withdrawn"], self.imi).status_code, 200)
        self.on_today()
        m["todays_own"] = self.raise_nc(due_on=self.due)["car_number"]                  # today's CAR is never in the box
        return m

    def test_the_box_is_identical_to_the_old_code_path(self):
        m = self.build_mix()
        rec = DailyRecord.objects.select_related("abattoir").get(pk=self.today_rid)
        for now in (None, datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=30)):
            with self.subTest(now=now):
                new, old = follow_up_lines(rec, now), old_follow_up_lines(rec, now)
                self.assertEqual(json.dumps(new, sort_keys=False), json.dumps(old, sort_keys=False))
        self.assertEqual(self.state()["follow_up"]["cars"], old_follow_up_lines(rec))

    def test_the_box_shows_exactly_the_cars_the_rule_names(self):
        m = self.build_mix()
        box = {c["car_number"]: c for c in self.state()["follow_up"]["cars"]}
        want = {"raised_not_issued": "raised", "issued_overdue": "issued", "awaiting_check": "awaiting_check",
                "awaiting_review_minor": "awaiting_review", "awaiting_review_checked": "awaiting_review", "round2_not_effective": "issued",
                "round2_returned": "issued", "due_changed": "issued", "fsa_staff": "issued", "withdrawn_awaiting": "withdrawn",
                "replacement": "raised", "closed_then_withdrawn": "withdrawn"}
        self.assertEqual(sorted(box), sorted(m[k] for k in want))
        for k, status in want.items():
            with self.subTest(car=k):
                self.assertEqual(box[m[k]]["status"], status)
        for k in ("closed_accepted", "closed_no_reply", "withdrawn_in_error", "withdrawn_replaced", "todays_own"):
            self.assertNotIn(m[k], box)
        self.assertIn("overdue", box[m["issued_overdue"]]["flags"])
        self.assertIn("overdue", box[m["round2_returned"]]["flags"])
        self.assertEqual(box[m["round2_not_effective"]]["round_no"], 2)
        self.assertIn("late_arrival", box[m["round2_not_effective"]]["flags"])
        self.assertIn("date_to_be_checked", box[m["awaiting_review_minor"]]["flags"])
        self.assertEqual(box[m["due_changed"]]["due_on"], self.day(21))
        self.assertIn("awaiting_replacement", box[m["withdrawn_awaiting"]]["flags"])
        self.assertIn("awaiting_replacement", box[m["closed_then_withdrawn"]]["flags"])
        self.assertEqual(box[m["fsa_staff"]]["recipient_type_label"], "FSA staff")
        self.assertNotIn("insp2", json.dumps(list(box.values())))
        self.assertEqual(box[m["awaiting_check"]]["mark"], "entered by the inspector for the recipient (abattoir)")
        self.assertIsNone(box[m["raised_not_issued"]]["mark"])

    def test_the_morning_fingerprint_and_chain_do_not_depend_on_the_box(self):
        before = self.state()
        self.build_mix()
        rec = DailyRecord.objects.get(pk=self.today_rid)
        from .test_car_a1_raise_details import chain_problems
        self.assertEqual(chain_problems(self.old.pk), [])
        self.assertEqual(chain_problems(rec.pk), [])
        after = self.state()
        self.assertEqual(after["facts_hash"], before["facts_hash"])
