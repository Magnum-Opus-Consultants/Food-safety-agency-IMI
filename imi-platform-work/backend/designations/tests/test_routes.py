"""People and designations, the shared staffing route and the Access page (Louis's office design; builder C, 30 Nov 2026).

Tested here, on made-up data only:
- office/designations/staffing has the contract's shape, in the caller's scope; required = guideline (+ the register's Department extra),
  compared with the people DESIGNATED and placed (Louis: designated, not registered); red / amber / green as the design's staffing();
- the PEO, the NEO and industry see the received list and the certificate only: no submission dates, no document counts, no
  applications, no province contacts; they cannot write (403); a regional manager outside the province gets 404;
- the designation flow writes to the server with a history line each time: attach a document (its NAME only), submit (refused without a
  province contact), remind, record the designation received (refused without a reference), send a copy;
- the Access page reads the real role table; the seed is made-up only and safe to run twice.
"""
from django.core.management import call_command
from django.test import TestCase

from designations.models import Designation, DesignationDocument, DesignationEvent, ProvinceContact
from designations.staffing import GUIDELINE, staffing
from people.models import Abattoir, Assignment, Person
from register.models import AbattoirProfile

B = "/api/v1/office/designations/"


def person(login, roles, has_login=True):
    p = Person.create_with_user(login, f"{login} (invented)", password=None, has_login=has_login)
    for role, st, sv in roles:
        Assignment.objects.create(person=p, role_id=role, scope_type=st, scope_value=sv)
    return p


def abattoir(code, prov, kind="R", reg=100, client=True, days=None, **extra):
    a = Abattoir.objects.create(code=code, name=f"{code} (invented)", species_group="poultry" if kind == "P" else "red_meat",
                                province=prov, tier="medium", chiller_count=2)
    AbattoirProfile.objects.create(abattoir=a, kind=kind, fsa_client=client, registered_capacity=reg, operating_days=days or [1, 2, 3, 4, 5],
                                   **extra)
    return a


def world(tc):
    tc.a = abattoir("T-A", "PN", reg=100)                     # guideline 51-100 units: 1 MI + 1 ME, vet 2 h/week
    tc.b = abattoir("T-B", "PN", reg=150, extra_role="ME", extra_n=1, extra_ref="Department letter T-1 (made-up)",
                    extra_date="14 Aug 2026", extra_by="PEO PN (made-up)", extra_reason="Hygiene findings", extra_review="Mar 2027")
    tc.c = abattoir("T-C", "PS", reg=18)                      # 3-20 units: 1 MI
    tc.d = abattoir("T-D", "PN", reg=45, client=False)        # another assignee
    tc.ho = person("t-ho", [("ho", "national", "")])
    tc.ceo = person("t-ceo", [("ceo", "national", "")])
    tc.rm = person("t-rm", [("rm", "province", "PN")])
    tc.rm_s = person("t-rm-s", [("rm", "province", "PS")])
    tc.arm = person("t-arm", [("arm", "province", "PN")])
    tc.peo = person("t-peo", [("peo", "province", "PN")])
    tc.neo = person("t-neo", [("neo", "national", "")])
    tc.ind = person("t-ind", [("industry", "abattoir", "T-A")])
    tc.vet = person("t-vet", [("veterinarian", "abattoir", "T-A")])
    tc.insp = person("t-insp", [("inspector", "abattoir", "T-A")])
    tc.mi = person("t-mi", [("inspector", "abattoir", "T-A")], has_login=False)
    tc.me = person("t-me", [("inspector", "abattoir", "T-A")], has_login=False)
    tc.d_mi = Designation.objects.create(person=tc.mi, abattoir=tc.a, role="MI", status="designated", reference="T-DES-01",
                                         designated_by="PEO PN")
    tc.d_me = Designation.objects.create(person=tc.me, abattoir=tc.a, role="ME", status="not_started")
    tc.d_c = Designation.objects.create(person=tc.mi, abattoir=tc.c, role="MI", status="designated", reference="T-DES-02")


class StaffingRules(TestCase):
    """The design's staffing() on its own (no database)."""

    def b(self, kind="R", reg=100, client=True):
        return {"kind": kind, "registered": reg, "client": client, "days": [1, 2, 3, 4, 5]}

    def test_the_guideline_bands(self):
        self.assertEqual(staffing(self.b(reg=100), {"MI": 1, "ME": 1})["total"], {"MI": 1, "ME": 1})
        self.assertEqual(staffing(self.b(reg=600), {})["total"], {"MI": 2, "ME": 4})
        self.assertEqual(staffing(self.b(kind="P", reg=60000), {})["total"], {"MI": 1, "PME": 1})
        self.assertEqual(len(GUIDELINE["redmeat"]), 8)

    def test_red_amber_green_and_other_assignee(self):
        self.assertEqual(staffing(self.b(), {"MI": 0, "ME": 1})["status"], "red")
        s = staffing(self.b(), {"MI": 1, "ME": 0})
        self.assertEqual((s["status"], s["text"], s["short"]), ("amber", "Short 1 examiner", 1))
        self.assertEqual(staffing(self.b(reg=300), {"MI": 2, "ME": 2})["text"], "Dedicated classifier needed")
        self.assertEqual(staffing(self.b(reg=300), {"MI": 2, "ME": 3, "CL": 1})["text"], "Meets (+1 above)")
        self.assertEqual(staffing(self.b(client=False), {})["status"], "na")

    def test_game_follows_the_peo_determination_and_unknown_capacity_says_so(self):
        from types import SimpleNamespace
        s = staffing(self.b(kind="G", reg=40), {"MI": 1, "ME": 1}, peo=SimpleNamespace(inspectors=1, examiners=1, reference="PEO X"))
        self.assertEqual((s["total"], s["status"]), ({"MI": 1, "ME": 1}, "green"))
        self.assertIn("PEO determination", s["basis"])
        s = staffing(self.b(reg=None), {"MI": 1})
        self.assertEqual(s["status"], "na")
        self.assertIn("not on the register", s["basis"])


class RouteCase(TestCase):
    def setUp(self):
        world(self)

    def call(self, who, path, body=None):
        self.client.logout()
        if who is not None:
            self.client.force_login(who.user)
        if body is None:
            return self.client.get(B + path)
        return self.client.post(B + path, body, content_type="application/json")


class StaffingRoute(RouteCase):
    def test_the_contract_shape_and_only_designated_people_count(self):
        r = self.call(self.ho, "staffing")
        self.assertEqual(r.status_code, 200, r.content)
        rows = {x["code"]: x for x in r.json()["abattoirs"]}
        self.assertEqual(set(rows), {"T-A", "T-B", "T-C", "T-D"})
        a = rows["T-A"]
        for k in ("code", "name", "province", "status", "required", "designated", "gap"):
            self.assertIn(k, a)
        self.assertEqual(set(a["required"]), {"MI", "ME", "PME", "CL"})
        self.assertEqual(set(a["designated"]), {"MI", "ME", "PME", "CL"})
        self.assertEqual(a["required"], {"MI": 1, "ME": 1, "PME": 0, "CL": 0})
        self.assertEqual(a["designated"]["ME"], 0)                       # placed but awaiting designation: does not count
        self.assertEqual((a["status"], a["gap"]), ("amber", 1))
        self.assertEqual(rows["T-B"]["required"]["ME"], 3)                # 1 MI + 2 ME (guideline) + 1 ME (Department)
        self.assertEqual(rows["T-B"]["extra"]["ref"], "Department letter T-1 (made-up)")
        self.assertEqual(rows["T-B"]["status"], "red")
        self.assertEqual(rows["T-C"]["status"], "green")
        self.d_me.status, self.d_me.reference = "designated", "T-DES-03"
        self.d_me.save()
        rows = {x["code"]: x for x in self.call(self.ho, "staffing").json()["abattoirs"]}
        self.assertEqual(rows["T-A"]["status"], "green")

    def test_the_scope_of_each_role(self):
        codes = lambda who: {x["code"] for x in self.call(who, "staffing").json()["abattoirs"]}
        self.assertEqual(codes(self.rm), {"T-A", "T-B", "T-D"})
        self.assertEqual(codes(self.peo), {"T-A", "T-B", "T-D"})
        self.assertEqual(codes(self.rm_s), {"T-C"})
        self.assertEqual(codes(self.neo), {"T-A", "T-B", "T-C", "T-D"})
        self.assertEqual(codes(self.ind), {"T-A"})
        for who in (self.vet, self.insp, None):
            self.assertIn(self.call(who, "staffing").status_code, (401, 403))


class PeopleRoute(RouteCase):
    def test_head_office_and_regional_managers_see_applications_dates_and_documents(self):
        for who in (self.ho, self.rm, self.arm):
            d = self.call(who, "people").json()
            self.assertTrue(d["can_act"])
            self.assertIn("applications", d)
            self.assertIn("contacts", d)
            self.assertEqual([x["name"] for x in d["applications"]], ["t-me (invented)"])
            got = [r for r in d["register"] if r["ok"]]
            self.assertTrue(all("submitted" in r and "docs_have" in r for r in got))

    def test_read_only_roles_see_the_received_list_and_the_certificate_only(self):
        self.d_me.status, self.d_me.submitted_on = "submitted", "2026-10-28"
        self.d_me.save()
        for who in (self.peo, self.neo, self.ind, self.ceo):
            d = self.call(who, "people").json()
            self.assertFalse(d["can_act"], who)
            self.assertNotIn("applications", d)
            self.assertNotIn("contacts", d)
            for r in d["register"] + d["received"]:
                self.assertNotIn("submitted", r)
                self.assertNotIn("docs_have", r)
            pills = [p["pill"] for a in d["abattoirs"] for p in a["people"]]
            self.assertFalse(any("on" in p for p in pills))                   # never the submission date
            self.assertIn({"k": "awaiting"}, pills)
        self.assertEqual({a["code"] for a in self.call(self.ind, "people").json()["abattoirs"]}, {"T-A"})

    def test_a_person_placed_through_the_accounts_without_a_record_is_listed_not_counted(self):
        d = self.call(self.ho, "people").json()
        a = next(x for x in d["abattoirs"] if x["code"] == "T-A")
        self.assertIn("t-insp (invented)", [p["name"] for p in a["people"]])
        self.assertEqual(a["designated"]["MI"], 1)

    def test_vets_and_others_are_refused(self):
        for who in (self.vet, self.insp, None):
            self.assertIn(self.call(who, "people").status_code, (401, 403))


class DesignationFlow(RouteCase):
    def test_the_whole_flow_writes_to_the_server_with_a_history(self):
        pk = self.d_me.pk
        r = self.call(self.rm, f"{pk}/documents", {"item": "Proof of payment", "file_name": "C:\\scans\\payment.pdf"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(DesignationDocument.objects.get(designation_id=pk, item="Proof of payment").file_name, "payment.pdf")
        self.assertEqual(Designation.objects.get(pk=pk).status, "pack_incomplete")
        self.assertEqual(self.call(self.rm, f"{pk}/documents", {"item": "Not on the list", "file_name": "x.pdf"}).status_code, 400)
        r = self.call(self.rm, f"{pk}/submit", {})
        self.assertEqual((r.status_code, r.json()["detail"]), (400, "no_contact"))
        self.assertEqual(self.call(self.rm, "contacts", {"province": "PN", "name": "Officer PN (made-up)", "email": "bad"}).status_code, 400)
        self.assertEqual(self.call(self.rm, "contacts", {"province": "PN", "name": "Officer PN (made-up)",
                                                         "email": "officer.pn@example.invalid"}).status_code, 200)
        # security review 30 Nov 2026 (H2): another province's contact is refused, and the list holds only the caller's provinces
        from designations.common import NINE
        other = next(p for p in NINE if p != "PN")
        self.assertEqual(self.call(self.rm, "contacts", {"province": other, "name": "x", "email": ""}).status_code, 403)
        self.assertEqual({c["province"] for c in self.call(self.rm, "people").json()["contacts"]}, {"PN"})
        self.assertEqual(self.call(self.rm, f"{pk}/remind", {}).status_code, 400)          # nothing submitted yet
        r = self.call(self.rm, f"{pk}/submit", {})
        self.assertEqual(r.status_code, 200, r.content)
        f = r.json()
        self.assertEqual(f["status"], "submitted")
        self.assertEqual(f["mail"]["to"], "Officer PN (made-up) <officer.pn@example.invalid>")
        self.assertEqual(f["mail"]["files"], ["payment.pdf"])
        self.assertEqual(self.call(self.ho, f"{pk}/remind", {}).status_code, 200)
        self.assertEqual(len(Designation.objects.get(pk=pk).reminders), 1)
        self.assertEqual(self.call(self.rm, f"{pk}/copy", {"to": ["rm"]}).status_code, 400)  # not designated yet
        r = self.call(self.rm, f"{pk}/received", {"reference": " ", "letter_date": "12 Nov 2026"})
        self.assertEqual((r.status_code, r.json()["detail"]), (400, "reference_required"))
        self.assertEqual(self.call(self.rm, f"{pk}/received", {"reference": "R-1", "letter_date": "not a date"}).status_code, 400)
        r = self.call(self.rm, f"{pk}/received", {"reference": "DES-R-1", "letter_date": "12 Nov 2026"})
        self.assertEqual(r.status_code, 200, r.content)
        d = Designation.objects.get(pk=pk)
        self.assertEqual((d.status, d.reference, str(d.letter_date), d.designated_by), ("designated", "DES-R-1", "2026-11-12", "PEO PN"))
        self.assertEqual(d.updated_by, self.rm)
        self.assertEqual(self.call(self.rm, f"{pk}/copy", {"to": ["abm", "self", "nobody"]}).status_code, 200)
        whats = list(DesignationEvent.objects.filter(designation_id=pk).values_list("what", flat=True))
        self.assertEqual(len(whats), 5, whats)
        self.assertTrue(whats[1].startswith("Application submitted and mailed to Officer PN"))
        self.assertIn("Designation received, reference DES-R-1", whats[3])
        self.assertTrue(all(e.who_name.startswith("t-") for e in DesignationEvent.objects.filter(designation_id=pk)))
        file_ = self.call(self.ho, f"{pk}").json()
        self.assertTrue(file_["designated"])
        self.assertEqual(len(file_["history"]), 5)
        self.assertEqual(self.call(self.ho, "staffing").json()["abattoirs"][0]["status"], "green")

    def test_read_only_roles_cannot_write_and_scope_is_checked(self):
        pk = self.d_me.pk
        writes = [(f"{pk}/documents", {"item": "Proof of payment", "demo": True}), (f"{pk}/documents/remove", {"item": "Proof of payment"}),
                  (f"{pk}/submit", {}), (f"{pk}/received", {"reference": "X"}), (f"{pk}/remind", {}), (f"{pk}/copy", {"to": ["rm"]}),
                  ("contacts", {"province": "PN", "name": "x", "email": ""})]
        for who in (self.peo, self.neo, self.ind, self.ceo, self.vet, self.insp):
            for path, body in writes:
                self.assertEqual(self.call(who, path, body).status_code, 403, (who.login_name, path))
            self.assertEqual(self.call(who, f"{pk}").status_code, 403)
        self.assertEqual(self.call(self.rm_s, f"{pk}/documents", {"item": "Proof of payment", "demo": True}).status_code, 404)
        self.assertEqual(self.call(self.rm_s, f"{pk}").status_code, 404)
        self.assertFalse(DesignationDocument.objects.exists())
        self.assertFalse(ProvinceContact.objects.exists())

    def test_a_classifier_is_not_a_designation(self):
        cl = Designation.objects.create(person=self.me, abattoir=self.b, role="CL", status="not_applicable")
        self.assertEqual(self.call(self.ho, f"{cl.pk}/submit", {}).status_code, 400)


class AccessRoute(RouteCase):
    def test_the_real_role_table(self):
        r = self.call(self.peo, "access")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        roles = {x["code"]: x for x in d["roles"]}
        self.assertIn("designations.act", roles["rm"]["permissions"])
        self.assertNotIn("designations.act", roles["peo"]["permissions"])
        self.assertNotIn("designations.act", roles["ceo"]["permissions"])
        self.assertIn("designations.read", roles["industry"]["permissions"])
        self.assertEqual(roles["peo"]["by_province"].get("PN"), 1)
        self.assertEqual(d["mine"], [{"role": "peo", "province": "PN"}])
        self.assertEqual(d["provinces"][:9][0], "Eastern Cape")
        for who in (self.vet, self.insp, None):
            self.assertIn(self.call(who, "access").status_code, (401, 403))


class SeedCommand(TestCase):
    def test_made_up_only_and_safe_to_run_twice(self):
        abattoir("A01", "Gauteng", reg=300, staff_mi=2, staff_me=2, staff_cl=1)
        Abattoir.objects.filter(code="A01").update(name="Kestrel Red Meat (demo)")
        abattoir("A11", "North West", reg=150)
        Abattoir.objects.filter(code="A11").update(name="Sekelbos Abattoir (demo)")
        call_command("seed_designations", verbosity=0)
        n = (Person.objects.count(), Designation.objects.count(), DesignationDocument.objects.count(), ProvinceContact.objects.count())
        call_command("seed_designations", verbosity=0)
        self.assertEqual(n, (Person.objects.count(), Designation.objects.count(), DesignationDocument.objects.count(),
                             ProvinceContact.objects.count()))
        made = Person.objects.filter(login_name__startswith="demo-")
        self.assertTrue(made.exists())
        self.assertTrue(all(p.display_name.endswith("(demo)") and not p.has_login and p.is_invented for p in made))
        self.assertEqual(Designation.objects.filter(abattoir__code="A01").count(), 6)     # 2 MI, 2 ME, 1 CL, 1 vet (Vet 01)
        self.assertTrue(ProvinceContact.objects.filter(email__endswith="@example.invalid").count() == 9)
