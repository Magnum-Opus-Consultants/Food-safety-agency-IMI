"""Item 2: the set-up tables (who and where) and the invented-data seed tool.

Written before the code. Every test here names the rule it guards.
"""
import io
import os
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.test import TestCase

from people import models as m
from people.guards import NotInventedError, assert_all_invented
from people.scope import permissions_of


class RoleAndPermissionTableTests(TestCase):
    def test_slice1_roles_exist(self):
        codes = set(m.AppRole.objects.values_list("role_code", flat=True))
        for r in ("inspector", "arm", "rm", "imi_manager", "ho", "caretaker", "peo", "neo", "industry", "abattoir_manager"):
            self.assertIn(r, codes)

    def test_no_row_means_not_allowed_for_outside_roles(self):
        # design section 6: PEO, NEO, industry and abattoir manager have NO permission in slice 1
        for r in ("peo", "neo", "industry", "abattoir_manager"):
            self.assertEqual(m.RolePermission.objects.filter(role_id=r).count(), 0, r)

    def test_inspector_cannot_decide_corrections_or_settle(self):
        perms = set(m.RolePermission.objects.filter(role_id="inspector").values_list("permission", flat=True))
        self.assertIn("sync.morning", perms)
        self.assertNotIn("correction.decide", perms)
        self.assertNotIn("conflict.settle", perms)

    def test_only_rm_settles_conflicts(self):
        # Louis, 12 Nov 2026: only the regional manager settles the second change
        roles = set(m.RolePermission.objects.filter(permission="conflict.settle").values_list("role_id", flat=True))
        self.assertEqual(roles, {"rm"})

    def test_caretaker_has_no_business_data(self):
        perms = set(m.RolePermission.objects.filter(role_id="caretaker").values_list("permission", flat=True))
        self.assertEqual(perms, {"health.read"})


class PersonTests(TestCase):
    def setUp(self):
        self.ab = m.Abattoir.objects.create(code="INV-T", name="Test abattoir (invented)", species_group="red_meat",
                                            province="Invented Province North", tier="low")

    def test_login_name_is_unique_ignoring_capitals(self):
        m.Person.create_with_user("Insp9", "Inspector Nine (invented)", password=None)
        with self.assertRaises(IntegrityError), transaction.atomic():
            m.Person.create_with_user("insp9", "Another (invented)", password=None)

    def test_person_holds_no_personal_numbers(self):
        # design section 6: no ID number, cell number, birth date, pay or private e-mail in any table
        names = {f.name.lower() for f in m.Person._meta.get_fields()}
        for bad in ("id_number", "cell", "cellphone", "phone", "birth", "birth_date", "pay", "salary", "email", "private_email"):
            self.assertNotIn(bad, names)

    def test_no_assignment_no_permission(self):
        p = m.Person.create_with_user("nobody", "Nobody (invented)", password=None)
        self.assertEqual(permissions_of(p), set())

    def test_one_person_may_hold_two_roles(self):
        p = m.Person.create_with_user("louis-like", "Two roles (invented)", password=None)
        m.Assignment.objects.create(person=p, role_id="arm", scope_type="province", scope_value="Invented Province North")
        m.Assignment.objects.create(person=p, role_id="rm", scope_type="province", scope_value="Invented Province North")
        self.assertIn("conflict.settle", permissions_of(p))
        self.assertIn("correction.decide", permissions_of(p))

    def test_expired_assignment_gives_nothing(self):
        import datetime
        p = m.Person.create_with_user("old", "Old (invented)", password=None)
        m.Assignment.objects.create(person=p, role_id="rm", scope_type="national", scope_value="",
                                    valid_from=datetime.date(2020, 1, 1), valid_to=datetime.date(2020, 12, 31))
        self.assertEqual(permissions_of(p), set())

    def test_switched_off_person_has_no_permission(self):
        p = m.Person.create_with_user("off", "Off (invented)", password=None)
        m.Assignment.objects.create(person=p, role_id="rm", scope_type="national", scope_value="")
        p.active = False
        p.save()
        self.assertEqual(permissions_of(p), set())


class DatabaseChecksTests(TestCase):
    def _sql(self, sql, params=()):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute(sql, params)

    def test_chiller_count_between_1_and_20_in_the_database(self):
        for bad in (0, 21):
            with self.assertRaises(IntegrityError):
                self._sql("INSERT INTO people_abattoir (abattoir_id, code, name, species_group, province, tier, chiller_count, is_invented, active)"
                          " VALUES (gen_random_uuid(), %s, 'x', 'red_meat', 'p', 'low', %s, true, true)", (f"BAD{bad}", bad))

    def test_species_group_is_checked_in_the_database(self):
        with self.assertRaises(IntegrityError):
            self._sql("INSERT INTO people_abattoir (abattoir_id, code, name, species_group, province, tier, chiller_count, is_invented, active)"
                      " VALUES (gen_random_uuid(), 'BADSP', 'x', 'fish', 'p', 'low', 2, true, true)")

    def test_scope_type_is_checked_in_the_database(self):
        p = m.Person.create_with_user("sc", "Scope (invented)", password=None)
        with self.assertRaises(IntegrityError):
            self._sql("INSERT INTO people_assignment (person_id, role_id, scope_type, scope_value) VALUES (%s, 'rm', 'planet', 'x')",
                      (p.person_id,))

    def test_session_and_device_store_only_hashes(self):
        names = {f.name for f in m.LoginSession._meta.get_fields()} | {f.name for f in m.Device._meta.get_fields()}
        self.assertIn("token_hash", names)
        self.assertNotIn("token", names)


class InventedGuardTests(TestCase):
    def test_guard_passes_when_everything_is_invented(self):
        m.Abattoir.objects.create(code="INV-G", name="G (invented)", species_group="red_meat", province="P", tier="low")
        assert_all_invented()

    def test_guard_refuses_a_real_abattoir_row(self):
        from .kinds import wrong_kind_allowed           # real sign-in S5: the database refuses this row; forced in to test the guard
        with wrong_kind_allowed():
            m.Abattoir.objects.create(code="REAL1", name="Not invented", species_group="red_meat", province="P", tier="low", is_invented=False)
        with self.assertRaises(NotInventedError):
            assert_all_invented()

    def test_guard_refuses_a_real_person_row(self):
        p = m.Person.create_with_user("realish", "Not invented", password=None)
        p.is_invented = False
        from .kinds import wrong_kind_allowed           # real sign-in S5: forced in to test the guard
        with wrong_kind_allowed():
            p.save()
        with self.assertRaises(NotInventedError):
            assert_all_invented()


class SeedToolTests(TestCase):
    def _seed(self, env=None):
        out = io.StringIO()
        with mock.patch.dict(os.environ, env or {}, clear=False):
            call_command("seed_invented", stdout=out)
        return out.getvalue()

    def test_seed_makes_invented_rows_only(self):
        self._seed({"IMI_SEED_PASSWORD": "a-long-typed-password-for-this-run"})
        self.assertGreaterEqual(m.Abattoir.objects.count(), 2)
        self.assertGreaterEqual(m.Person.objects.count(), 6)
        self.assertFalse(m.Abattoir.objects.filter(is_invented=False).exists())
        self.assertFalse(m.Person.objects.filter(is_invented=False).exists())
        for p in m.Person.objects.all():
            self.assertIn("(invented)", p.display_name)
        assert_all_invented()

    def test_seed_uses_the_typed_password_and_never_prints_it(self):
        out = self._seed({"IMI_SEED_PASSWORD": "a-long-typed-password-for-this-run"})
        self.assertNotIn("a-long-typed-password-for-this-run", out)
        insp = m.Person.objects.get(login_name="insp1")
        self.assertTrue(insp.user.check_password("a-long-typed-password-for-this-run"))

    def test_seed_without_a_typed_password_makes_one_and_prints_it_once(self):
        env = {k: v for k, v in os.environ.items() if k != "IMI_SEED_PASSWORD"}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True):
            call_command("seed_invented", stdout=out)
        text = out.getvalue()
        line = [ln for ln in text.splitlines() if ln.startswith("Password for every invented person (shown once):")]
        self.assertEqual(len(line), 1)
        pw = line[0].split(":", 1)[1].strip()
        self.assertGreaterEqual(len(pw), 16)
        self.assertTrue(m.Person.objects.get(login_name="rm1").user.check_password(pw))

    def test_seed_twice_changes_nothing(self):
        self._seed({"IMI_SEED_PASSWORD": "a-long-typed-password-for-this-run"})
        n = (m.Abattoir.objects.count(), m.Person.objects.count(), m.Assignment.objects.count())
        self._seed({"IMI_SEED_PASSWORD": "a-long-typed-password-for-this-run"})
        self.assertEqual(n, (m.Abattoir.objects.count(), m.Person.objects.count(), m.Assignment.objects.count()))

    def test_seed_refuses_when_a_real_row_exists(self):
        from .kinds import wrong_kind_allowed           # real sign-in S5: forced in to test the seed's own guard
        with wrong_kind_allowed():
            m.Abattoir.objects.create(code="REAL2", name="Not invented", species_group="red_meat", province="P", tier="low", is_invented=False)
        with self.assertRaises(CommandError):
            self._seed({"IMI_SEED_PASSWORD": "a-long-typed-password-for-this-run"})

    def test_reset_passwords_needs_a_typed_password_and_touches_invented_people_only(self):
        self._seed({"IMI_SEED_PASSWORD": "a-long-typed-password-for-this-run"})
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"IMI_SEED_PASSWORD": "another-long-password-for-reset"}):
            call_command("seed_invented", "--reset-passwords", stdout=out)
        self.assertNotIn("another-long-password-for-reset", out.getvalue())
        self.assertTrue(m.Person.objects.get(login_name="rm1").user.check_password("another-long-password-for-reset"))
        env = {k: v for k, v in os.environ.items() if k != "IMI_SEED_PASSWORD"}
        with mock.patch.dict(os.environ, env, clear=True), self.assertRaises(CommandError):
            call_command("seed_invented", "--reset-passwords", stdout=io.StringIO())

    def test_seed_refuses_a_short_typed_password(self):
        with self.assertRaises(CommandError):
            self._seed({"IMI_SEED_PASSWORD": "short"})
