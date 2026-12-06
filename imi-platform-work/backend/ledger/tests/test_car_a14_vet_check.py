"""Batch A part 2, item A14 (design addendum 11 v2.6, 2.3 step 5, 2.4, 2.6; D3; P2-1; P2-12; N3): the vet's check on site, on the vet's
page (`vet.nc_check`, permission `vet.nc_check`), with the round the page showed (`round_no`).

Louis's ruling (14 Nov 2026, vet slice 2; repeated for part 2): where both exist, the vet's own decision counts over the inspector's
entry. For the check on site: in the SAME round the vet's check is the effective one. Invented people and dates only."""
from django.db import DatabaseError

from ledger import car
from ledger.models import NcCheck, NonConformance
from people.models import Assignment, Person

from .helpers import person, raw_sql
from .test_car_a1_raise_details import chain_problems
from .test_car_a8_review_and_close import A8Case


class A14Case(A8Case):
    def setUp(self):
        super().setUp()
        self.vet_a = person("vet-a14", [("veterinarian", "abattoir", "INV-A")])
        self.vet_c = person("vet-c14", [("veterinarian", "abattoir", "INV-C")])
        self.vet_nl = Person.create_with_user("vet-nl14", "Dr No Login (invented)", password=None, has_login=False)
        Assignment.objects.create(person=self.vet_nl, role_id="veterinarian", scope_type="abattoir", scope_value="INV-A")

    def vet_check(self, number, effective, who=None, round_no=None, **extra):
        c = self.car(number)
        self.client.force_login((who or self.vet_a).user)
        body = {"effective": effective, "note": "Seen on site by the vet (test)",
                "round_no": c["round_no"] if round_no is None else round_no, **extra}
        return self.client.post(f"/api/v1/vet/records/{c['record_id']}/cars/{c['nc_id']}/check", body, content_type="application/json")

    def vet_list(self, who=None):
        self.client.force_login((who or self.vet_a).user)
        return self.client.get("/api/v1/vet/cars")

    def ready(self):
        n = self.ready_major()
        self.assertEqual(self.car(n)["status"], "awaiting_check")
        return n


class A14RefusalTests(A14Case):
    def test_a_vet_of_another_abattoir_is_refused(self):
        n = self.ready()
        r = self.vet_check(n, True, who=self.vet_c)
        self.assertEqual(r.status_code, 403, r.content)
        self.assertNotIn(n, [c["car_number"] for c in self.vet_list(self.vet_c).json()["cars"]])
        self.assertEqual(self.car(n)["status"], "awaiting_check")

    def test_a_vet_without_a_login_is_refused(self):
        n = self.ready()
        r = self.vet_check(n, True, who=self.vet_nl)
        self.assertEqual(r.status_code, 403, r.content)
        self.assertEqual(self.vet_list(self.vet_nl).status_code, 403)
        self.assertEqual(self.car(n)["status"], "awaiting_check")

    def test_not_effective_without_a_new_due_date_is_refused(self):
        n = self.ready()
        r = self.vet_check(n, False)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (422, "due_date_required"))
        r = self.vet_check(n, "no", new_due_on=self.day(5))
        self.assertEqual((r.status_code, r.json()["reason_code"]), (422, "malformed"))
        r = self.vet_check(n, True, round_no="1")
        self.assertEqual((r.status_code, r.json()["reason_code"]), (422, "malformed"))
        self.assertEqual(self.car(n)["status"], "awaiting_check")

    def test_an_inspector_or_a_manager_cannot_use_the_vet_route(self):
        n = self.ready()
        for who in (self.insp1, self.rm, self.imi):
            with self.subTest(who=who.login_name):
                self.assertEqual(self.vet_check(n, True, who=who).status_code, 403)

    def test_a_car_not_issued_yet_cannot_be_checked_by_the_vet(self):
        n = self.raise_nc(due_on=self.due)["car_number"]
        r = self.vet_check(n, True, round_no=1)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (409, "car_not_issued"))

    def test_the_database_holds_the_vet_check_rules(self):
        n = self.ready()
        c = self.car(n)
        base = ("INSERT INTO ledger_ncvetcheck (check_id, nc_id, record_id, message_id, vet_id, effective, note, new_due_on, round_no, counts,"
                " flags, recorded_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, '', %s, 1, true, '[]', now())")
        for who, eff, due in ((self.vet_nl, True, None), (self.vet_c, True, None), (self.insp1, True, None), (self.rm, True, None),
                              (self.vet_a, False, None)):
            with self.subTest(who=who.login_name, eff=eff), self.assertRaises(DatabaseError):
                raw_sql(base, (c["nc_id"], self.rid, self.receipt().pk, who.pk, eff, due))
        raw_sql(base, (c["nc_id"], self.rid, self.receipt().pk, self.vet_a.pk, True, None))
        for sql in ("UPDATE ledger_ncvetcheck SET effective = false", "DELETE FROM ledger_ncvetcheck"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                raw_sql(sql)
        self.assertEqual(chain_problems(self.rid), [])


class A14CheckTests(A14Case):
    def test_an_effective_vet_check_moves_a_major_to_awaiting_review_and_the_rm_may_accept(self):
        n = self.ready()
        r = self.vet_check(n, True)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["counts"])
        self.assertEqual(self.car(n)["status"], "awaiting_review")
        n9 = next(x for x in self.register(self.rm).json()["rows"] if x["N2"] == n)["N9"]
        self.assertTrue(n9.startswith(f"vet {self.vet_a.display_name}, ") and n9.endswith("effective: Yes"), n9)
        self.assertIn("vet", self.print_of(n, self.rm).json()["check_on_site"])
        self.assertEqual(self.review(n, self.rm).status_code, 200)                      # the database agrees: the vet's check counts
        self.assertEqual(self.car(n)["status"], "closed")
        self.assertEqual(chain_problems(self.rid), [])

    def test_not_effective_starts_a_new_round_exactly_as_the_inspectors_check_does(self):
        n = self.ready()
        r = self.vet_check(n, False, new_due_on=self.day(-1))
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()["counts"], r.json()["round_no"]), (True, 2))
        c = self.car(n)
        self.assertEqual((c["status"], c["round_no"], c["round_due_on"]), ("issued", 2, self.day(-1)))
        self.assertIn("overdue", c["flags"])
        nc = NonConformance.objects.get(car_number=n)
        self.assertEqual([x["no"] for x in car.rounds(nc)], [1, 2])
        late = self.reply(n, round_no=1)                                               # a round-1 reply typed offline
        self.assertFalse(late["counts"])
        self.assertTrue(self.reply(n, round_no=2)["counts"])
        self.assertEqual(self.car(n)["status"], "awaiting_check")                     # round 2 needs its own check
        self.assertEqual(self.review(n, self.rm).status_code, 409)                     # program AND database: round 2 is not checked
        self.assertEqual(self.vet_check(n, True).status_code, 200)
        self.assertEqual(self.review(n, self.rm).status_code, 200)

    def test_the_vets_check_counts_over_the_inspectors_in_the_same_round(self):
        # (a) the inspector said effective, then the vet said NOT effective: the vet's counts, round 2 starts
        n = self.ready()
        self.assertTrue(self.check(n, True)["counts"])
        self.assertEqual(self.car(n)["status"], "awaiting_review")
        r = self.vet_check(n, False, new_due_on=self.day(4), round_no=1)
        self.assertEqual((r.status_code, r.json()["counts"], r.json()["round_no"]), (200, True, 2))
        self.assertEqual(self.car(n)["status"], "issued")
        self.assertEqual(self.review(n, self.rm).status_code, 409)                     # round 1's acceptance is no longer possible
        # (b) the vet said effective, then the inspector said NOT effective in the same round: the vet's stands
        m = self.ready()
        self.assertEqual(self.vet_check(m, True).status_code, 200)
        ins = self.check(m, False, new_due_on=self.day(4), round_no=1)
        self.assertEqual(ins["outcome"], "accepted", ins)
        self.assertFalse(ins["counts"])
        self.assertIn("vet_check_counts", ins["flags"])
        c = self.car(m)
        self.assertEqual((c["status"], c["round_no"]), ("awaiting_review", 1))
        line = next(x for x in c["checks"] if x["check_id"] == ins["check_id"])
        self.assertIn("the vet's check of this round counts: this one does not", line["flag_texts"])
        self.assertEqual(self.review(m, self.rm).status_code, 200)                      # the database agrees (round 1, vet effective)
        self.assertEqual(chain_problems(self.rid), [])

    def test_a_round_1_vet_check_arriving_after_a_new_round_started_does_not_count(self):
        n = self.ready()
        self.assertEqual(self.review(n, self.rm, outcome="returned", text="Not good enough (test)", new_due_on=self.day(6)).status_code, 200)
        r = self.vet_check(n, True, round_no=1)                                         # the page still showed round 1
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(r.json()["counts"])
        self.assertIn("typed_for_an_earlier_round", r.json()["flags"])
        c = self.car(n)
        self.assertEqual((c["status"], c["round_no"]), ("issued", 2))
        self.assertIn("late_arrival", c["flags"])
        # an unknown (higher) round is stored, flagged, does not count (B4)
        r = self.vet_check(n, False, round_no=7, new_due_on=self.day(3))
        self.assertEqual((r.status_code, r.json()["counts"]), (200, False))
        self.assertIn("round_number_not_known", r.json()["flags"])
        self.assertEqual(self.car(n)["round_no"], 2)

    def test_a_vet_check_after_the_inspectors_not_effective_is_flagged_for_the_regional_manager(self):
        n = self.ready()
        self.check(n, False, new_due_on=self.day(4))                                  # round 2 started by the inspector
        r = self.vet_check(n, True, round_no=1)
        self.assertFalse(r.json()["counts"])
        self.assertIn("typed_for_an_earlier_round", r.json()["flags"])
        self.assertIn("late_arrival", self.car(n)["flags"])

    def test_the_vets_list_shows_own_abattoirs_and_never_an_fsa_staff_name(self):
        n = self.ready()
        s = self.ready_major(recipient_type="fsa_staff", recipient_person_id=str(self.insp2.pk))
        res = self.vet_list()
        self.assertEqual(res.status_code, 200)
        cars = {c["car_number"]: c for c in res.json()["cars"]}
        self.assertEqual(set(cars), {n, s})
        self.assertEqual((cars[n]["round_no"], cars[n]["status"]), (1, "awaiting_check"))
        self.assertEqual(cars[s]["recipient_type_label"], "FSA staff")
        self.assertNotIn(self.insp2.display_name, res.content.decode())
        self.assertEqual(self.vet_list(self.vet_c).json()["cars"], [])
        self.assertEqual(self.vet_check(n, True).status_code, 200)
        self.review(n, self.rm)
        self.assertNotIn(n, [c["car_number"] for c in self.vet_list().json()["cars"]])     # closed: off the list

    def test_vet_check_lines_are_on_the_phone_picture_with_the_mark(self):
        n = self.ready()
        self.vet_check(n, True)
        vc = self.car(n)["vet_checks"]
        self.assertEqual(len(vc), 1)
        self.assertEqual((vc[0]["vet"], vc[0]["effective"], vc[0]["counts"], vc[0]["round_no"]), (self.vet_a.display_name, True, True, 1))
        self.assertEqual(vc[0]["mark"], "the vet's own check")
        self.assertEqual(NcCheck.objects.count(), 0)                                    # the inspector's table is untouched
