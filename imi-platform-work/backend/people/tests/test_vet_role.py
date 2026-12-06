"""The vet role's foundation (design addendum 08 section 4, R27; Louis 14 Nov 2026: vets get logins, 5 vets for the pilot).

Role 'veterinarian': assigned per ABATTOIR only (the database refuses a province or national vet), reads the set-up, the form, the
record and the alerts of its own abattoirs, and nothing else (deny by default). The vet's own decisions on detained carcasses are slice 2
(not built here). A listed vet with no login (has_login false) can never sign in. Development: 5 INVENTED vets from the seed tool."""
import io
import os

from django.core.management import call_command
from django.db import DatabaseError, IntegrityError, transaction
from django.test import TestCase

from ledger.tests.helpers import person
from ledger.tests.test_decisions import MorningCase
from people.models import Assignment, Person, RolePermission

# vet slice 2 (people/0009, R29): vet.decide and vet.confirm added; vet.line_stop stays TO BE CONFIRMED and is NOT granted
VET_PERMS = {"setup.read", "form.read", "record.read", "alert.read", "vet.decide", "vet.confirm", "vet.nc_check"}   # vet.nc_check: batch A part 2, A14 (people/0040)
VET_PERMS |= {"report.read"}      # reporting (reports/0002, 28 Nov 2026): the reports of the vet's own abattoirs only


class VetRoleTests(MorningCase):
    def setUp(self):
        super().setUp()
        self.vet_a = person("vet-a", [("veterinarian", "abattoir", "INV-A")])
        self.vet_c = person("vet-c", [("veterinarian", "abattoir", "INV-C")])

    def get(self, who, url):
        self.client.logout()
        self.client.force_login(who.user)
        return self.client.get(url)

    def test_the_role_carries_exactly_the_read_permissions(self):
        self.assertEqual(set(RolePermission.objects.filter(role_id="veterinarian").values_list("permission", flat=True)), VET_PERMS)

    def test_a_vet_is_assigned_per_abattoir_only(self):
        for st, sv in (("province", "PN"), ("national", "")):
            with self.subTest(scope=st), self.assertRaises((IntegrityError, DatabaseError)), transaction.atomic():
                Assignment.objects.create(person=self.vet_a, role_id="veterinarian", scope_type=st, scope_value=sv)

    def test_a_vet_reads_the_record_of_its_own_abattoir_only(self):
        self.assertEqual(self.get(self.vet_a, f"/api/v1/records/{self.rid}/state").status_code, 200)
        self.assertNotIn(self.get(self.vet_a, f"/api/v1/records/{self.rid}/morning-report").status_code, (401, 403))
        self.assertEqual(self.get(self.vet_c, f"/api/v1/records/{self.rid}/state").status_code, 403)
        mine = [r for r in self.get(self.vet_a, "/api/v1/manager/today").json()["records"] if r["record_id"] == self.rid]
        self.assertTrue(mine)
        self.assertEqual([r for r in self.get(self.vet_c, "/api/v1/manager/today").json()["records"] if r["record_id"] == self.rid], [])
        self.assertEqual(self.get(self.vet_a, "/api/v1/manager/alerts").status_code, 200)

    def test_a_vet_may_not_record_the_morning_or_do_any_manager_action(self):
        self.client.force_login(self.vet_a.user)
        self.assertEqual(self.client.post("/api/v1/sync", {}, content_type="application/json").status_code, 403)
        self.assertEqual(self.get(self.vet_a, f"/api/v1/records/{self.rid}/ledger").status_code, 403)
        self.assertEqual(self.get(self.vet_a, "/api/v1/manager/conflicts").status_code, 403)
        self.assertEqual(self.get(self.vet_a, "/api/v1/manager/corrections").status_code, 403)
        self.assertEqual(self.get(self.vet_a, "/api/v1/open-days").status_code, 403)
        self.client.force_login(self.vet_a.user)
        r = self.client.post("/api/v1/manager/site-settings/set", {"abattoir_id": str(self.ab_a.abattoir_id), "item_key": "pre.ster",
                                                                  "required_readings": 3, "reason": "x"}, content_type="application/json")
        self.assertEqual(r.status_code, 403)

    def test_a_vet_gets_no_phone_token(self):
        self.vet_a.user.set_password("an-invented-password-for-the-test")
        self.vet_a.user.save()
        with self.settings(IMI_ENV="development"):
            r = self.client.post("/api/v1/auth/login", {"login_name": "vet-a", "password": "an-invented-password-for-the-test", "client": "phone"},
                                 content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
            self.assertEqual(r.status_code, 403)
            r = self.client.post("/api/v1/auth/login", {"login_name": "vet-a", "password": "an-invented-password-for-the-test", "client": "web"},
                                 content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["roles"], ["veterinarian"])

    def test_a_listed_vet_with_no_login_can_never_sign_in(self):
        p = Person.create_with_user("vet-listed", "Vet Listed (invented, no login)", password="an-invented-password-for-the-test", has_login=False)
        Assignment.objects.create(person=p, role_id="veterinarian", scope_type="abattoir", scope_value="INV-A")
        with self.settings(IMI_ENV="development"):
            r = self.client.post("/api/v1/auth/login", {"login_name": "vet-listed", "password": "an-invented-password-for-the-test", "client": "web"},
                                 content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
            self.assertEqual(r.status_code, 401)
        self.client.force_login(p.user)                                  # even a session forced on it is refused at the wall
        self.assertIn(self.client.get(f"/api/v1/records/{self.rid}/state").status_code, (401, 403))


class SeedVetTests(TestCase):
    def test_the_seed_tool_makes_5_invented_vets_assigned_to_abattoirs(self):
        os.environ["IMI_SEED_PASSWORD"] = "an-invented-seed-password-16+"
        try:
            call_command("seed_invented", stdout=io.StringIO())
            call_command("seed_invented", stdout=io.StringIO())          # twice: nothing new
        finally:
            os.environ.pop("IMI_SEED_PASSWORD", None)
        vets = Person.objects.filter(assignments__role_id="veterinarian").distinct()
        self.assertEqual(vets.count(), 5)
        for v in vets:
            self.assertTrue(v.is_invented and "(invented)" in v.display_name, v.display_name)
            self.assertEqual(set(v.assignments.values_list("scope_type", flat=True)), {"abattoir"})
