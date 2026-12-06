"""The Evaluations tab of the office website (Louis's design, 6 Nov 2026): routes, scope, the form rules, the history, the seed.

FSA-internal: PEO, NEO and industry (and vets, inspectors, the signed-out) get 403 on EVERY evaluation route. A regional manager sees and
evaluates the people of his provinces only; head office everyone; the CEO reads only. Made-up people and abattoirs only.
"""
import datetime
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, transaction
from django.test import TestCase

from people.models import Abattoir, Assignment, Person
from people.tests.kinds import mark_database

from evaluations import logic
from evaluations.models import EvalFormVersion, Evaluation, EvaluationEvent, Evaluee

TODAY = datetime.date(2026, 11, 30)       # Q4 2026: Q1-Q3 2026 are the columns, Q3 the arrears, Q4 due by 31 Dec 2026


def person(login, roles, display=None):
    p = Person.create_with_user(login, display or f"{login} (invented)", password=None)
    for r, st, sv in roles:
        Assignment.objects.create(person=p, role_id=r, scope_type=st, scope_value=sv)
    return p


def paper(p, ab, year, q, marks, total=104, form="rm"):
    """A complete evaluation recorded from the paper form (as the seed makes them)."""
    v = EvalFormVersion.objects.get(form_id=form, version_no=1)
    day = logic.quarter_start(year, q) + datetime.timedelta(days=20)
    return Evaluation.objects.create(person=p, abattoir=ab, form_version=v, grade="MI", entry="paper", status="complete", reason="Routine",
                                     marks=marks, denominator=total, band=logic.band_of(marks, total), evaluated_on=day, year=year,
                                     quarter=q, evaluator_label=logic.EVALUATOR_DEFAULT)


class EvalCase(TestCase):
    def setUp(self):
        p = mock.patch("evaluations.logic.today", return_value=TODAY)
        p.start()
        self.addCleanup(p.stop)
        self.ab_n = Abattoir.objects.create(code="EV-N", name="North (invented)", species_group="red_meat", province="PN", tier="high")
        self.ab_n2 = Abattoir.objects.create(code="EV-N2", name="North poultry (invented)", species_group="poultry", province="PN", tier="medium")
        self.ab_s = Abattoir.objects.create(code="EV-S", name="South (invented)", species_group="red_meat", province="PS", tier="low")
        self.i1 = person("ev-i1", [("inspector", "abattoir", "EV-N")], "Inspector One (invented)")
        self.i2 = person("ev-i2", [("inspector", "abattoir", "EV-N")], "Examiner Two (invented)")
        self.i3 = person("ev-i3", [("inspector", "abattoir", "EV-N2")], "PME Three (invented)")
        self.i4 = person("ev-i4", [("inspector", "abattoir", "EV-S")], "Inspector Four (invented)")
        self.rm = person("ev-rm", [("rm", "province", "PN")])
        self.arm = person("ev-arm", [("arm", "province", "PN")])
        self.rm_s = person("ev-rms", [("rm", "province", "PS")])
        self.imi = person("ev-imi", [("imi_manager", "national", "")])
        self.ho = person("ev-ho", [("ho", "national", "")])
        self.ceo = person("ev-ceo", [("ceo", "national", "")])
        self.peo = person("ev-peo", [("peo", "province", "PN")])
        self.neo = person("ev-neo", [("neo", "national", "")])
        self.ind = person("ev-ind", [("industry", "abattoir", "EV-N")])
        self.vet = person("ev-vet", [("veterinarian", "abattoir", "EV-N")])
        # a head office person who also holds an inspector assignment is NOT evaluated
        self.both = person("ev-both", [("inspector", "abattoir", "EV-N"), ("ho", "national", "")])
        Evaluee.objects.create(person=self.i3, grade="PME", role_name="Poultry meat examiner Level II", set_by="test")
        for pp, ab in ((self.i1, self.ab_n), (self.i2, self.ab_n), (self.i4, self.ab_s)):
            paper(pp, ab, 2026, 1, 95)
            paper(pp, ab, 2026, 2, 90)
        paper(self.i1, self.ab_n, 2026, 3, 100)       # 96,15 %: Proficient
        paper(self.i4, self.ab_s, 2026, 3, 80)        # 76,92 %: Retrain
        # i2 and i3 have no Q3: the arrears

    def as_(self, who):
        self.client.force_login(who.user)

    def get(self, who, url):
        self.as_(who)
        return self.client.get("/api/v1/office/" + url)

    def post(self, who, url, body=None):
        self.as_(who)
        return self.client.post("/api/v1/office/" + url, body or {}, content_type="application/json")

    def draft(self, who, p, form="croc"):
        r = self.post(who, "evaluations/draft", {"person_id": str(p.pk), "form_code": form})
        self.assertIn(r.status_code, (200, 201), r.content)
        return r.json()

    def act(self, who, ev_id, **body):
        return self.post(who, f"evaluations/e/{ev_id}/act", body)


class OutsideRolesNeverSeeEvaluations(EvalCase):
    def test_peo_neo_industry_vet_inspector_and_signed_out_get_403_on_every_route(self):
        ev = Evaluation.objects.filter(person=self.i1).first()
        routes = [("get", "evaluations/summary"), ("get", "evaluations/overview"), ("get", "evaluations/forms"),
                  ("get", f"evaluations/people/{self.i1.pk}"), ("post", "evaluations/draft"), ("get", f"evaluations/e/{ev.pk}"),
                  ("post", f"evaluations/e/{ev.pk}/act"), ("post", f"evaluations/e/{ev.pk}/printed")]
        from core.access import api_routes
        mine = [p for p, _ in api_routes() if p.startswith("api/v1/office/evaluations")]
        self.assertEqual(len(mine), len(routes), mine)
        for who in (self.peo, self.neo, self.ind, self.vet, self.i1):
            for method, url in routes:
                with self.subTest(who=who.login_name, url=url):
                    r = self.get(who, url) if method == "get" else self.post(who, url, {"person_id": str(self.i1.pk), "form_code": "croc",
                                                                                          "action": "answer", "code": "A.1.1", "value": "y"})
                    self.assertEqual(r.status_code, 403, r.content)
        self.client.logout()
        for method, url in routes:
            r = self.client.get("/api/v1/office/" + url) if method == "get" else self.client.post("/api/v1/office/" + url, {}, content_type="application/json")
            self.assertIn(r.status_code, (401, 403))
        self.assertEqual(EvaluationEvent.objects.count(), 0)          # nothing was written by any refused call


class SummaryAndList(EvalCase):
    def test_the_shared_summary_has_the_contract_shape_and_follows_the_scope(self):
        r = self.get(self.ho, "evaluations/summary")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(set(d), {"people", "q3_overdue", "q4_due", "by_abattoir"})
        self.assertEqual(d["people"], 4)                       # i1, i2, i3, i4 (not the head office person with an inspector role)
        self.assertEqual(d["q3_overdue"], 2)                   # i2 and i3
        self.assertEqual(d["q4_due"], 4)                       # everyone owes Q4, whether or not Q3 is overdue
        self.assertEqual(d["by_abattoir"], [{"code": "EV-N", "overdue": 1}, {"code": "EV-N2", "overdue": 1}, {"code": "EV-S", "overdue": 0}])
        d = self.get(self.rm, "evaluations/summary").json()
        self.assertEqual((d["people"], d["q3_overdue"], d["q4_due"]), (3, 2, 3))
        self.assertEqual({x["code"] for x in d["by_abattoir"]}, {"EV-N", "EV-N2"})
        d = self.get(self.rm_s, "evaluations/summary").json()
        self.assertEqual((d["people"], d["q3_overdue"], d["q4_due"]), (1, 0, 1))
        for who in (self.arm, self.imi, self.ceo):
            self.assertEqual(self.get(who, "evaluations/summary").status_code, 200)

    def test_the_list_has_the_quarters_the_bands_and_only_people_in_scope(self):
        d = self.get(self.rm, "evaluations/overview").json()
        self.assertEqual([q["label"] for q in d["quarters"]], ["Q1 2026", "Q2 2026", "Q3 2026"])
        self.assertEqual((d["current"]["label"], d["current"]["end_text"]), ("Q4 2026", "31 Dec 2026"))
        self.assertEqual(d["previous"]["end_text"], "30 Sep 2026")
        names = [r["name"] for r in d["people"]]
        self.assertNotIn("Inspector Four (invented)", names)       # South
        self.assertNotIn("ev-both (invented)", names)
        one = next(r for r in d["people"] if r["person_id"] == str(self.i1.pk))
        self.assertEqual(one["results"]["2026-Q3"]["band"], "Proficient")
        self.assertAlmostEqual(one["results"]["2026-Q3"]["pct"], 96.1538, places=3)
        self.assertEqual(one["latest"]["band"], "Proficient")
        self.assertFalse(one["prev_overdue"])
        self.assertTrue(one["current_due"])
        self.assertEqual(one["form_no"], "SOP-MSA-RM-B004 V5")
        self.assertEqual(one["completed_by"], "Regional manager or the Department")
        two = next(r for r in d["people"] if r["person_id"] == str(self.i2.pk))
        self.assertIsNone(two["results"]["2026-Q3"])
        self.assertTrue(two["prev_overdue"])
        three = next(r for r in d["people"] if r["person_id"] == str(self.i3.pk))
        self.assertEqual((three["grade"], three["designated_form"], three["latest"]), ("PME", "poul", None))
        self.assertEqual(three["form_no"], "SOP-MSA-PM-B004-1 V1")
        self.assertTrue(d["can_write"])
        self.assertFalse(self.get(self.ceo, "evaluations/overview").json()["can_write"])

    def test_the_forms_are_the_designs_versioned_forms(self):
        d = self.get(self.rm, "evaluations/forms").json()
        f = d["forms"]
        self.assertEqual((f["croc"]["total"], f["poul"]["total"], f["ost"]["total"]), (74, 43, 47))
        self.assertTrue(f["croc"]["built"] and f["poul"]["built"] and f["ost"]["built"])
        self.assertFalse(f["rm"]["built"])
        self.assertEqual(len(f["rm"]["known_questions"]), 8)
        self.assertEqual(f["croc"]["doc"], ["SOP-MSA-CM-C004", "V5", "1 December 2024", "1 January 2025"])
        for code, n in (("croc", 74), ("poul", 43), ("ost", 47)):
            self.assertEqual(sum(len(g["items"]) for s in f[code]["sections"] for g in s["groups"]), n)
        self.assertEqual(f["croc"]["sections"][0]["groups"][0]["items"][0]["code"], "A.1.1")
        self.assertEqual(d["no_form"], "No form exists (McAuley, 4 Nov 2026)")
        self.assertEqual(len(d["register"]), 10)

    def test_one_persons_evaluations(self):
        d = self.get(self.rm, f"evaluations/people/{self.i1.pk}").json()
        self.assertEqual([e["quarter_label"] for e in d["evaluations"]], ["Q3 2026", "Q2 2026", "Q1 2026"])
        self.assertEqual(d["evaluations"][0]["form_no"], "SOP-MSA-RM-B004 V5")
        self.assertEqual(self.get(self.rm, f"evaluations/people/{self.i4.pk}").status_code, 404)
        self.assertEqual(self.get(self.rm, "evaluations/people/not-a-uuid").status_code, 404)
        self.assertEqual(self.get(self.ho, f"evaluations/people/{self.i4.pk}").status_code, 200)


class FillingInAForm(EvalCase):
    def test_a_full_evaluation_with_a_refusal_to_sign(self):
        ev = self.draft(self.rm, self.i1, "croc")
        self.assertEqual(ev["status"], "draft")
        self.assertEqual(ev["quarter_label"], "Q4 2026")
        again = self.draft(self.rm, self.i1, "croc")
        self.assertEqual(again["evaluation_id"], ev["evaluation_id"])          # one evaluation being filled in per person and form
        eid = ev["evaluation_id"]
        r = self.act(self.rm, eid, action="sign", key="s1")
        self.assertEqual(r.status_code, 409)                                   # the signatures open when every item is answered
        self.assertEqual(self.act(self.rm, eid, action="answer", code="A.1.1", value="na").status_code, 422)   # no N/A in section A
        self.assertEqual(self.act(self.rm, eid, action="answer", code="Z.9", value="y").status_code, 422)
        r = self.act(self.rm, eid, action="answer", code="C.25", value="na")
        self.assertEqual(r.json()["score"]["sec"]["C"]["na"], 1)
        r = self.act(self.rm, eid, action="example")
        sc = r.json()["score"]
        self.assertTrue(sc["done"])
        self.assertEqual((sc["y"], sc["na"], sc["denominator"]), (68, 1, 73))
        self.assertAlmostEqual(sc["pct"], 68 / 73 * 100)
        self.assertEqual(sc["band"], "Coaching")
        self.assertEqual(self.act(self.rm, eid, action="reason", reason="Made up").status_code, 422)
        self.act(self.rm, eid, action="reason", reason="Routine")
        r = self.act(self.rm, eid, action="sign", key="s1")
        self.assertTrue(r.json()["s1"])
        self.assertEqual(r.json()["evaluator"], self.rm.display_name)
        self.assertEqual(self.act(self.rm, eid, action="answer", code="A.1.1", value="n").status_code, 409)   # locked while signed
        r = self.act(self.rm, eid, action="sign", key="refused")
        self.assertEqual(r.json()["status"], "draft")                          # a refusal needs its reason
        self.assertEqual(self.act(self.rm, eid, action="sign", key="s2").status_code, 409)
        r = self.act(self.rm, eid, action="why", why="Does not agree (made up)")
        d = r.json()
        self.assertEqual(d["status"], "complete")
        self.assertEqual((d["result"]["band"], d["quarter_label"], d["evaluated_on"]), ("Coaching", "Q4 2026", "2026-11-30"))
        row = Evaluation.objects.get(pk=eid)
        self.assertEqual((row.marks, row.na_count, row.denominator, row.year, row.quarter), (68, 1, 73, 2026, 4))
        self.assertEqual(row.updated_by, self.rm)
        whats = [h[2] for h in d["history"]]
        for line in ("Answer C.25: N/A", "Example answers filled in (demo)", "Reason set: Routine", "Signed by the evaluator",
                     "Person evaluated refused to sign", "Reason for refusing to sign recorded: Does not agree (made up)"):
            self.assertIn(line, whats)
        self.assertTrue(whats[0].startswith("Evaluation started:"))
        self.assertTrue(whats[-1].startswith("Evaluation complete: 93,15 % · Coaching (Q4 2026)"))
        # complete: FSA's record; nothing changes any more (a print is still noted)
        self.assertEqual(self.act(self.rm, eid, action="clear").status_code, 409)
        self.assertEqual(self.act(self.rm, eid, action="sign", key="s1").status_code, 409)
        r = self.post(self.rm, f"evaluations/e/{eid}/printed")
        self.assertEqual(r.json()["history"][-1][2], "Printed (paper SOP layout)")
        # the list now shows Q4 done for this person
        d = self.get(self.rm, "evaluations/summary").json()
        self.assertEqual(d["q4_due"], 2)
        one = next(r for r in self.get(self.rm, "evaluations/overview").json()["people"] if r["person_id"] == str(self.i1.pk))
        self.assertEqual((one["current"]["band"], one["form_no"], one["completed_by"]), ("Coaching", "SOP-MSA-CM-C004 V5", self.rm.display_name))

    def test_both_sign_withdraw_and_clear(self):
        eid = self.draft(self.arm, self.i3, "poul")["evaluation_id"]
        self.act(self.arm, eid, action="example")
        self.act(self.arm, eid, action="sign", key="s1")
        r = self.act(self.arm, eid, action="sign", key="s1")                  # withdrawn
        self.assertFalse(r.json()["s1"])
        self.assertIn("Evaluator's signature withdrawn", [h[2] for h in r.json()["history"]])
        self.act(self.arm, eid, action="sign", key="s2")
        self.assertEqual(self.act(self.arm, eid, action="sign", key="refused").status_code, 409)
        r = self.act(self.arm, eid, action="clear")
        d = r.json()
        self.assertEqual((d["answers"], d["s1"], d["s2"], d["refused"]), ({}, False, False, False))
        self.act(self.arm, eid, action="example")
        self.act(self.arm, eid, action="reason", reason="Competency assessment")
        self.act(self.arm, eid, action="sign", key="s2")
        d = self.act(self.arm, eid, action="sign", key="s1").json()
        self.assertEqual(d["status"], "complete")                             # poultry example: 40 / 43
        self.assertEqual(d["result"]["band"], "Coaching")
        self.assertAlmostEqual(d["result"]["pct"], round(40 / 43 * 100, 4))

    def test_a_form_that_is_not_built_cannot_be_filled_in(self):
        r = self.post(self.rm, "evaluations/draft", {"person_id": str(self.i1.pk), "form_code": "rm"})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.post(self.rm, "evaluations/draft", {"person_id": str(self.i1.pk), "form_code": "nope"}).status_code, 422)

    def test_the_regional_manager_cannot_reach_another_province(self):
        r = self.post(self.rm, "evaluations/draft", {"person_id": str(self.i4.pk), "form_code": "croc"})
        self.assertEqual(r.status_code, 404)
        south = self.draft(self.rm_s, self.i4, "croc")["evaluation_id"]
        self.assertEqual(self.get(self.rm, f"evaluations/e/{south}").status_code, 404)
        self.assertEqual(self.act(self.rm, south, action="example").status_code, 404)
        self.assertEqual(self.post(self.rm, f"evaluations/e/{south}/printed").status_code, 404)
        self.assertEqual(self.get(self.ho, f"evaluations/e/{south}").status_code, 200)
        self.assertEqual(self.act(self.imi, south, action="example").status_code, 200)       # head office: everyone

    def test_the_ceo_reads_but_never_writes(self):
        eid = self.draft(self.ho, self.i1, "ost")["evaluation_id"]
        self.assertEqual(self.get(self.ceo, f"evaluations/e/{eid}").status_code, 200)
        self.assertFalse(self.get(self.ceo, f"evaluations/e/{eid}").json()["can_edit"])
        self.assertEqual(self.act(self.ceo, eid, action="example").status_code, 403)
        self.assertEqual(self.post(self.ceo, "evaluations/draft", {"person_id": str(self.i1.pk), "form_code": "croc"}).status_code, 403)
        self.assertEqual(self.post(self.ceo, f"evaluations/e/{eid}/printed").status_code, 200)

    def test_example_answers_only_on_a_made_up_database(self):
        eid = self.draft(self.rm, self.i1, "croc")["evaluation_id"]
        mark_database("real")
        try:
            self.assertEqual(self.act(self.rm, eid, action="example").status_code, 409)
        finally:
            mark_database("invented")


class Rules(EvalCase):
    def test_one_band_table_on_the_unrounded_percentage(self):
        self.assertEqual(logic.band_of(96, 100), "Proficient")
        self.assertEqual(logic.band_of(95999, 100000), "Coaching")
        self.assertEqual(logic.band_of(91, 100), "Coaching")
        self.assertEqual(logic.band_of(86, 100), "Verbal guidance")
        self.assertEqual(logic.band_of(80, 100), "Training")
        self.assertEqual(logic.band_of(7999, 10000), "Retrain")
        self.assertEqual(logic.band_of(70, 73), "Coaching")          # 95,89 %: shown as 95,9 but below 96, so not Proficient

    def test_quarters_are_calendar_quarters(self):
        self.assertEqual(logic.quarter_of(datetime.date(2026, 9, 30)), (2026, 3))
        self.assertEqual(logic.quarter_of(datetime.date(2026, 10, 1)), (2026, 4))
        self.assertEqual(logic.quarter_end(2026, 4), datetime.date(2026, 12, 31))
        past, cur = logic.quarters_now(datetime.date(2027, 2, 1))
        self.assertEqual([q["label"] for q in past] + [cur["label"]], ["Q2 2026", "Q3 2026", "Q4 2026", "Q1 2027"])

    def test_the_history_is_never_changed_or_deleted(self):
        eid = self.draft(self.rm, self.i1, "croc")["evaluation_id"]
        line = EvaluationEvent.objects.filter(evaluation_id=eid).first()
        with self.assertRaises(DatabaseError), transaction.atomic():
            EvaluationEvent.objects.filter(pk=line.pk).update(what="changed")
        with self.assertRaises(DatabaseError), transaction.atomic():
            EvaluationEvent.objects.filter(pk=line.pk).delete()
        with self.assertRaises(DatabaseError), transaction.atomic():
            Evaluation.objects.filter(pk=eid).delete()

    def test_the_seed_loads_the_designs_made_up_evaluations_and_is_safe_twice(self):
        out = StringIO()
        call_command("seed_evaluations", stdout=out)
        first = Evaluation.objects.count()
        self.assertIn("Q4 2026 is left to be done by everyone", out.getvalue())
        call_command("seed_evaluations", stdout=StringIO())
        self.assertEqual(Evaluation.objects.count(), first)
        self.assertFalse(Evaluation.objects.filter(year=2026, quarter=4).exists())
        self.assertTrue(Evaluation.objects.filter(person=self.i3, form_version__form_id="poul", entry="screen").exists())
        self.assertFalse(Evaluation.objects.filter(person=self.both).exists())
        self.assertTrue(Evaluee.objects.filter(person=self.i2, grade="ME").exists())     # "Examiner" in the name
        mark_database("real")
        try:
            with self.assertRaises(CommandError):
                call_command("seed_evaluations", stdout=StringIO())
        finally:
            mark_database("invented")
