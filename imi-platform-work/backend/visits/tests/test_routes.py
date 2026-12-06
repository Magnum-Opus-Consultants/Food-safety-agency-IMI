"""'My visits' (Louis's office design: renderVisits, visDuty, visChecklist; builder C, 30 Nov 2026). Made-up data only.

Tested here:
- the suggested stops: no formal visit for 90 days (quarterly), staffing short, an overdue or critical CAR (the ledger's own); remove and
  put back a stop; the scope of each role; the PEO, the NEO and industry are refused; the CEO reads but cannot write;
- who was on duty: the attendance register, else the daily records; only DESIGNATED and PRESENT people count toward the number the
  guideline requires; raise a staffing finding;
- a visit end to end: start, answer, notes for Partial and N/A, a severity for each No, previous findings, both signatures; submit is
  refused while anything is missing; the score (Yes 1, Partial 0,5, N/A left out, the on-duty answer filled in); locked after submit;
  the assistant asks for a change, only the regional manager approves it; every step leaves a history line; another province: 404.
"""
import datetime

from django.test import TestCase
from django.utils import timezone

from designations.models import Designation
from designations.tests.test_routes import abattoir, person
from ledger.tests.test_decisions import MorningCase
from register.models import AbattoirProfile
from visits.models import Attendance, PlanRemoval, StaffingFinding, Visit, VisitEvent

B = "/api/v1/office/visits/"


class Base:
    def call(self, who, path, body=None):
        self.client.logout()
        if who is not None:
            self.client.force_login(who.user)
        if body is None:
            return self.client.get(B + path)
        return self.client.post(B + path, body, content_type="application/json")


def world(tc):
    tc.a = abattoir("V-A", "PN", reg=100)            # 1 MI + 1 ME
    tc.c = abattoir("V-C", "PS", reg=18)             # 1 MI
    tc.g = abattoir("V-G", "PN", kind="G", reg=40)   # game: not a visit stop
    tc.ho = person("v-ho", [("ho", "national", "")])
    tc.ceo = person("v-ceo", [("ceo", "national", "")])
    tc.rm = person("v-rm", [("rm", "province", "PN")])
    tc.rm_s = person("v-rm-s", [("rm", "province", "PS")])
    tc.arm = person("v-arm", [("arm", "province", "PN")])
    tc.peo = person("v-peo", [("peo", "province", "PN")])
    tc.neo = person("v-neo", [("neo", "national", "")])
    tc.ind = person("v-ind", [("industry", "abattoir", "V-A")])
    tc.vet = person("v-vet", [("veterinarian", "abattoir", "V-A")])
    tc.mi = person("v-mi", [("inspector", "abattoir", "V-A")])
    tc.me = person("v-me", [("inspector", "abattoir", "V-A")])
    Designation.objects.create(person=tc.mi, abattoir=tc.a, role="MI", status="designated", reference="V-DES-1")
    tc.d_me = Designation.objects.create(person=tc.me, abattoir=tc.a, role="ME", status="not_started")
    tc.day = timezone.localdate() - datetime.timedelta(days=1)
    Attendance.objects.create(person=tc.mi, abattoir=tc.a, day=tc.day, status="present")
    Attendance.objects.create(person=tc.me, abattoir=tc.a, day=tc.day, status="present")


class PlanAndDuty(Base, TestCase):
    def setUp(self):
        world(self)

    def test_stops_in_scope_and_who_may_see_them(self):
        r = self.call(self.rm, "plan")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertEqual([s["code"] for s in d["stops"]], ["V-A"])        # the game abattoir is not a stop; V-C is another province
        s = d["stops"][0]
        self.assertEqual(s["type"], "Quarterly visit")
        self.assertIn("no formal visit recorded (quarterly: 90 days)", s["why"])
        self.assertTrue(d["can_write"] and d["can_approve"])
        self.assertEqual(d["acting"], "rm")
        self.assertEqual(d["attention"]["awaiting_designation"], 1)
        self.assertEqual({x["code"] for x in self.call(self.ho, "plan").json()["stops"]}, {"V-A", "V-C"})
        c = self.call(self.ceo, "plan").json()
        self.assertFalse(c["can_write"])
        self.assertEqual(self.call(self.ceo, "start", {"abattoir": "V-A"}).status_code, 403)
        for who in (self.peo, self.neo, self.ind, self.vet, self.mi, None):
            self.assertIn(self.call(who, "plan").status_code, (401, 403))
            self.assertIn(self.call(who, "duty?abattoir=V-A").status_code, (401, 403))

    def test_a_recent_visit_removes_the_quarterly_reason(self):
        Visit.objects.create(abattoir=self.a, by=self.rm, by_name="x", acting="rm", visit_type="Quarterly visit", status="submitted",
                             done_on=timezone.localdate() - datetime.timedelta(days=30))
        self.assertEqual(self.call(self.rm, "plan").json()["stops"], [])
        Visit.objects.all().update(done_on=timezone.localdate() - datetime.timedelta(days=91))
        self.assertIn("last formal visit 91 days ago", self.call(self.rm, "plan").json()["stops"][0]["why"])

    def test_staffing_short_makes_it_a_staffing_check(self):
        Designation.objects.filter(abattoir=self.a, role="MI").update(status="submitted", reference="")
        s = self.call(self.rm, "plan").json()["stops"][0]
        self.assertEqual(s["type"], "Staffing check")
        self.assertIn("staffing short: Short 1 inspector", s["why"])

    def test_remove_and_put_back_a_stop(self):
        self.assertEqual(self.call(self.rm, "plan/remove", {"abattoir": "V-A"}).status_code, 200)
        st = self.call(self.rm, "plan").json()["stops"][0]
        self.assertTrue(st["removed"])
        self.assertNotIn("day", st)
        self.assertFalse(self.call(self.ho, "plan").json()["stops"][0]["removed"])       # the removal is the person's own
        self.assertEqual(self.call(self.rm, "plan/restore", {"abattoir": "V-A"}).status_code, 200)
        self.assertFalse(self.call(self.rm, "plan").json()["stops"][0]["removed"])
        self.assertEqual(PlanRemoval.objects.count(), 1)                                 # the row stays, with the time it was put back
        self.assertEqual(self.call(self.rm, "plan/remove", {"abattoir": "V-C"}).status_code, 404)

    def test_only_designated_and_present_people_count(self):
        d = self.call(self.rm, "duty?abattoir=V-A").json()
        self.assertEqual(d["day"], self.day.isoformat())
        self.assertEqual(d["required"], {"MI": 1, "ME": 1})
        self.assertEqual(d["counting"], {"MI": 1, "ME": 0})                # the examiner was present but is not designated
        self.assertEqual(d["gap"], 1)
        rows = {r["name"]: r for r in d["rows"]}
        self.assertEqual((rows["v-me (invented)"]["attendance"], rows["v-me (invented)"]["counts"]), ("Present", False))
        self.d_me.status, self.d_me.reference = "designated", "V-DES-2"
        self.d_me.save()
        Attendance.objects.filter(person=self.me).update(status="leave")
        d = self.call(self.rm, "duty?abattoir=V-A").json()
        self.assertEqual((d["counting"], d["gap"]), ({"MI": 1, "ME": 0}, 1))   # designated but on leave: does not count
        Attendance.objects.filter(person=self.me).update(status="late")
        self.assertEqual(self.call(self.rm, "duty?abattoir=V-A").json()["gap"], 0)
        self.assertEqual(self.call(self.rm_s, "duty?abattoir=V-A").status_code, 404)

    def test_raise_a_staffing_finding(self):
        r = self.call(self.arm, "staffing-finding", {"abattoir": "V-A"})
        self.assertEqual((r.status_code, r.json()["made"], r.json()["gap"]), (200, True, 1))
        self.assertFalse(self.call(self.arm, "staffing-finding", {"abattoir": "V-A"}).json()["made"])
        self.assertEqual(StaffingFinding.objects.get().raised_by, self.arm)
        self.assertEqual(self.call(self.peo, "staffing-finding", {"abattoir": "V-A"}).status_code, 403)


class VisitFlow(Base, TestCase):
    def setUp(self):
        world(self)

    def save(self, who, vid, body, code=200):
        r = self.call(who, f"{vid}/save", body)
        self.assertEqual(r.status_code, code, r.content)
        return r.json()

    def test_a_visit_end_to_end(self):
        r = self.call(self.arm, "start", {"abattoir": "V-A"})
        self.assertEqual(r.status_code, 200, r.content)
        v = r.json()
        vid = v["id"]
        self.assertEqual((v["type"], v["acting"], v["status"]), ("Quarterly visit", "arm", "in_progress"))
        self.assertEqual(self.call(self.arm, "start", {"abattoir": "V-A"}).json()["id"], vid)     # one open visit per abattoir
        self.assertIn("answer every question", v["problems"])
        for q in ("S1", "S2", "H1", "H2", "M1", "M2"):
            v = self.save(self.arm, vid, {"answer": [q, "y"]})
        v = self.save(self.arm, vid, {"answer": ["D1", "p"]})
        v = self.save(self.arm, vid, {"answer": ["D2", "n"]})
        self.save(self.arm, vid, {"answer": ["D3", "y"]}, 400)
        self.assertEqual(v["problems"], ["write a note for each Partial or N/A", "choose a severity for each No", "both signatures"])
        self.assertEqual(self.call(self.arm, f"{vid}/submit", {}).status_code, 409)
        self.save(self.arm, vid, {"finding": ["S1", "Major"]}, 400)                              # a severity only for a No
        self.save(self.arm, vid, {"note": ["D1", "Attendance record not signed (made-up)."]})
        v = self.save(self.arm, vid, {"finding": ["D2", "Major"]})
        v = self.save(self.arm, vid, {"type": "Staffing check"})
        self.assertEqual(self.call(self.rm, f"{vid}/save", {"answer": ["S1", "n"]}).status_code, 403)   # only the visitor changes it
        self.assertEqual(self.call(self.arm, f"{vid}/sign", {"who": "official"}).status_code, 200)
        v = self.call(self.arm, f"{vid}/sign", {"who": "manager"}).json()
        self.assertEqual(v["problems"], [])
        # the score: on duty No (gap 1) = 0, six Yes = 6, one Partial = 0,5, one No = 0 -> 6,5 of 9
        self.assertEqual((v["score"]["points"], v["score"]["answered"], v["score"]["pct"]), (6.5, 9, 72.22))
        self.assertFalse(v["score"]["critical"])
        r = self.call(self.arm, f"{vid}/submit", {})
        self.assertEqual(r.status_code, 200, r.content)
        v = r.json()
        self.assertEqual(v["status"], "submitted")
        row = Visit.objects.get(pk=vid)
        self.assertEqual((float(row.score), row.done_on, row.visit_type, row.on_duty["gap"]), (72.22, timezone.localdate(), "Staffing check", 1))
        self.assertEqual(self.call(self.arm, f"{vid}/save", {"answer": ["S1", "n"]}).status_code, 409)     # locked
        self.assertTrue(v["can_request_change"])
        self.assertEqual(self.call(self.arm, f"{vid}/approve-change", {}).status_code, 403)                # the assistant cannot approve
        self.assertEqual(self.call(self.rm, f"{vid}/approve-change", {}).status_code, 409)                 # nothing requested yet
        self.assertEqual(self.call(self.arm, f"{vid}/request-change", {}).status_code, 200)
        r = self.call(self.rm, f"{vid}/approve-change", {})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()["status"], r.json()["signed_official"]), ("in_progress", False))
        whats = list(VisitEvent.objects.filter(visit_id=vid).values_list("what", flat=True))
        self.assertEqual(whats[0], "Visit started (Quarterly visit) as assistant regional manager")
        for w in ("Visit type changed: Quarterly visit to Staffing check", "Signed by the FSA official", "Signed by the abattoir manager",
                  "Submitted and locked", "Change requested (the regional manager approves)"):
            self.assertIn(w, whats)
        self.assertTrue(whats[-1].startswith("Change approved"))
        self.assertEqual(self.call(self.rm_s, f"{vid}").status_code, 404)
        self.assertEqual(self.call(self.peo, f"{vid}").status_code, 403)
        self.assertEqual(self.call(self.ho, "plan").json()["recent"], [])           # re-opened: no longer among the submitted

    def test_na_is_left_out_a_critical_says_so_and_close_without_saving(self):
        self.d_me.status, self.d_me.reference = "designated", "V-DES-2"
        self.d_me.save()
        vid = self.call(self.rm, "start", {"abattoir": "V-A"}).json()["id"]
        for q in ("S1", "S2", "H1", "H2", "M1", "M2", "D1"):
            self.save(self.rm, vid, {"answer": [q, "na"]})
        v = self.save(self.rm, vid, {"answer": ["D2", "n"]})
        v = self.save(self.rm, vid, {"finding": ["D2", "Critical"]})
        self.assertEqual((v["score"]["answered"], v["score"]["points"], v["score"]["na"]), (2, 1, 7))   # on duty Yes + the No
        self.assertTrue(v["score"]["critical"])
        r = self.call(self.rm, f"{vid}/discard", {})
        self.assertEqual(r.json()["status"], "discarded")
        self.assertEqual(self.call(self.rm, f"{vid}/save", {"answer": ["S1", "y"]}).status_code, 409)
        self.assertNotEqual(self.call(self.rm, "start", {"abattoir": "V-A"}).json()["id"], vid)


class WithTheLedger(Base, MorningCase):
    """The ledger's own day record and CAR at INV-A (made-up): presence from the daily record, the CAR in the plan and the visit."""

    def setUp(self):
        super().setUp()
        AbattoirProfile.objects.create(abattoir=self.ab_a, kind="R", fsa_client=True, registered_capacity=100, operating_days=[0, 1, 2, 3, 4, 5, 6])
        AbattoirProfile.objects.create(abattoir=self.ab_c, kind="R", fsa_client=True, registered_capacity=18, operating_days=[1, 2, 3, 4, 5])
        Designation.objects.create(person=self.insp1, abattoir=self.ab_a, role="MI", status="designated", reference="L-1")
        Designation.objects.create(person=self.insp2, abattoir=self.ab_a, role="ME", status="designated", reference="L-2")
        Visit.objects.create(abattoir=self.ab_a, by=self.rm, by_name="x", acting="rm", visit_type="Quarterly visit", status="submitted",
                             done_on=timezone.localdate() - datetime.timedelta(days=10))

    def test_presence_from_the_daily_record_and_the_critical_car(self):
        d = self.call(self.rm, "duty?abattoir=INV-A").json()
        rows = {r["name"]: r for r in d["rows"]}
        self.assertEqual((rows["insp1 (invented)"]["attendance"], rows["insp1 (invented)"]["source"]), ("Present", "daily record"))
        self.assertEqual(rows["insp2 (invented)"]["attendance"], "No attendance recorded")
        self.assertEqual((d["counting"], d["gap"]), ({"MI": 1, "ME": 0}, 1))
        self.assertEqual(self.call(self.rm, "plan").json()["stops"], [])           # visited 10 days ago, staffing fine on paper, no CAR
        self.nc("Critical")
        s = self.call(self.rm, "plan").json()["stops"][0]
        self.assertEqual((s["code"], s["type"]), ("INV-A", "Non-conformance verification"))
        self.assertIn("1 overdue or critical non-conformance", s["why"])
        v = self.call(self.rm, "start", {"abattoir": "INV-A"}).json()
        self.assertEqual(len(v["cars"]), 1)
        self.assertIn("answer every previous finding", v["problems"])
        car = v["cars"][0]["id"]
        self.assertEqual(self.call(self.rm, f"{v['id']}/save", {"previous": [car, "Made up answer"]}).status_code, 400)
        r = self.call(self.rm, f"{v['id']}/save", {"previous": [car, "Not done: keep open"]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertNotIn("answer every previous finding", r.json()["problems"])
