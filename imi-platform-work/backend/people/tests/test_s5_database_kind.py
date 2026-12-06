"""Real sign-in, item S5: the database's 'real' or 'made-up' mark (design 2.11; Louis 19 Nov 2026: real and made-up rows never in one
database; real names for the rehearsal). Written BEFORE the change.

The test database is made-up data, marked 'invented' by the test runner. A test that needs a real-data or an unmarked database switches
it inside its own transaction (people.tests.kinds), so every other test keeps its made-up database.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import TestCase, override_settings

from people.dbkind import check_database_kind, current_kind
from people.models import Abattoir, AccountEvent, Assignment, Person

from .kinds import mark_database, wrong_kind_allowed
from .test_signin import PW

ID_NO = "8001015009087"
PILOT = {"IMI_ENV": "pilot"}
BACKEND = Path(__file__).resolve().parents[2]


def sql(q, params=()):
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute(q, params)


def real_world():
    mark_database("real")
    Abattoir.objects.create(code="1/25R", name="Plant One", species_group="red_meat", province="Gauteng", tier="high", is_invented=False)
    p = Person.create_with_user("tnkosi", "T Nkosi", password=PW, is_invented=False)
    Assignment.objects.create(person=p, role_id="inspector", scope_type="abattoir", scope_value="1/25R")
    return p


def login(client, name, pw=PW, kind="phone"):
    return client.post("/api/v1/auth/login", {"login_name": name, "password": pw, "client": kind}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")


class TheMarkTests(TestCase):
    def test_the_test_database_is_marked_invented(self):
        self.assertEqual(current_kind(), "invented")

    def test_the_mark_is_never_changed_or_removed(self):
        for q in ("UPDATE people_databasekind SET kind = 'real'", "DELETE FROM people_databasekind", "TRUNCATE people_databasekind"):
            with self.subTest(q=q), self.assertRaises(DatabaseError):
                sql(q)
        with self.assertRaises(IntegrityError):
            sql("INSERT INTO people_databasekind (id, kind, set_at, set_by) VALUES (2, 'real', now(), 'x')")
        with self.assertRaises(CommandError):
            call_command("set_database_kind", "real", "--operator", "Someone Typing", stdout=io.StringIO())
        self.assertEqual(current_kind(), "invented")

    def test_set_database_kind_marks_an_unmarked_database_once_and_writes_history(self):
        mark_database(None)
        with self.assertRaises(CommandError):
            call_command("set_database_kind", "real", "--operator", "  ", stdout=io.StringIO())
        call_command("set_database_kind", "real", "--operator", "Ethan Example", stdout=io.StringIO())
        self.assertEqual(current_kind(), "real")
        self.assertEqual(AccountEvent.objects.filter(kind="database_marked").order_by("-event_no").first().detail["kind"], "real")
        with self.assertRaises(CommandError):
            call_command("set_database_kind", "invented", "--operator", "Ethan Example", stdout=io.StringIO())


class WrongKindRowsTests(TestCase):
    def test_a_real_row_is_refused_in_a_made_up_database(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Abattoir.objects.create(code="R1", name="Real", species_group="red_meat", province="P", tier="low", is_invented=False)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Person.create_with_user("realp", "Real P", password=None, is_invented=False)

    def test_a_made_up_row_is_refused_in_a_real_database(self):
        mark_database("real")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Abattoir.objects.create(code="I1", name="I (invented)", species_group="red_meat", province="P", tier="low")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Person.create_with_user("inv", "Inv (invented)", password=None)

    def test_plain_sql_cannot_mix_them_either(self):
        with self.assertRaises(IntegrityError):
            sql("INSERT INTO people_abattoir (abattoir_id, code, name, species_group, province, tier, chiller_count, is_invented, active)"
                " VALUES (gen_random_uuid(), 'SQL1', 'x', 'red_meat', 'p', 'low', 2, false, true)")
        Abattoir.objects.create(code="INV-X", name="X (invented)", species_group="red_meat", province="P", tier="low")
        with self.assertRaises(IntegrityError):
            sql("UPDATE people_abattoir SET is_invented = false WHERE code = 'INV-X'")

    def test_an_unmarked_database_takes_no_person_or_abattoir(self):
        mark_database(None)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Abattoir.objects.create(code="U1", name="U (invented)", species_group="red_meat", province="P", tier="low")


class DoorsTests(TestCase):
    @override_settings(IMI_ENV="development")
    def test_development_sign_in_works_on_the_made_up_database(self):
        p = Person.create_with_user("insp1", "Insp (invented)", password=PW)
        Abattoir.objects.create(code="INV-A", name="A (invented)", species_group="red_meat", province="P", tier="low")
        Assignment.objects.create(person=p, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        self.assertEqual(login(self.client, "insp1").status_code, 200)

    @override_settings(IMI_ENV="development")
    def test_development_sign_in_is_refused_on_a_real_database(self):
        from people.signin import open_door
        mark_database(None)
        self.assertEqual(self.client.get("/api/healthz").status_code, 200)      # the program started (unmarked, development)
        real_world()                                                              # ...and the database is marked real after
        r = login(self.client, "tnkosi")
        self.assertEqual(r.status_code, 503)
        self.assertIn("invented", r.json()["detail"])
        self.assertIsNone(open_door()[0])

    @override_settings(**PILOT)
    def test_the_password_door_opens_on_a_real_database_only(self):
        real_world()
        self.assertEqual(login(self.client, "tnkosi").status_code, 200)

    @override_settings(**PILOT)
    def test_the_password_door_stays_shut_on_the_made_up_database(self):
        from people.signin import open_door
        Person.create_with_user("insp1", "Insp (invented)", password=PW)
        self.assertIsNone(open_door()[0])                 # (and the program does not even start: StartUpCheckTests)

    @override_settings(**PILOT)
    def test_a_made_up_person_forced_into_a_real_database_is_still_refused(self):
        real_world()
        with wrong_kind_allowed():
            p = Person.create_with_user("forced", "Forced (invented)", password=PW, is_invented=True)
            Assignment.objects.create(person=p, role_id="inspector", scope_type="abattoir", scope_value="1/25R")
        self.assertEqual(login(self.client, "forced").status_code, 401)

    @override_settings(IMI_ENV="development")
    def test_an_unmarked_database_lets_nobody_sign_in(self):
        Person.create_with_user("insp1", "Insp (invented)", password=PW)
        mark_database(None)
        self.assertEqual(login(self.client, "insp1").status_code, 503)
        with override_settings(**PILOT):
            self.assertEqual(login(self.client, "insp1").status_code, 503)

    def test_a_kind_setting_that_disagrees_with_the_database_shuts_the_door(self):
        from people.signin import open_door
        with override_settings(IMI_ENV="development", IMI_DB_KIND="real"):
            self.assertIsNone(open_door()[0])
        with override_settings(IMI_ENV="development", IMI_DB_KIND="invented"):
            self.assertEqual(open_door()[0], "dev")


class StartUpCheckTests(TestCase):
    def test_in_process(self):
        with override_settings(IMI_ENV="development"):
            check_database_kind()
        with override_settings(IMI_ENV="pilot"), self.assertRaises(ImproperlyConfigured):
            check_database_kind()
        with override_settings(IMI_ENV="", IMI_DB_KIND="real"), self.assertRaises(ImproperlyConfigured):
            check_database_kind()
        mark_database(None)
        with override_settings(IMI_ENV="pilot"), self.assertRaises(ImproperlyConfigured):
            check_database_kind()
        with override_settings(IMI_ENV="development"):
            check_database_kind()                            # unmarked and made-up expected: starts; nobody signs in

    def _start(self, cmd, **env):
        """Start the program in a NEW process against this test database (marked invented by the test runner, committed)."""
        base = {k: v for k, v in os.environ.items() if k not in ("IMI_ENV", "IMI_PUBLIC_ORIGIN", "IMI_REHEARSAL", "IMI_DB_KIND")}
        env = {**base, "IMI_DB_NAME": connection.settings_dict["NAME"], **env}
        return subprocess.run(cmd, cwd=str(BACKEND), env=env, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)

    def test_runserver_refuses_to_start_on_the_wrong_kind(self):
        r = self._start([sys.executable, "manage.py", "runserver", "127.0.0.1:3489", "--noreload", "--skip-checks"],
                        IMI_ENV="pilot", IMI_PUBLIC_ORIGIN="https://imi.example.invalid")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refusing to start", r.stderr)

    def test_the_web_program_loads_on_the_right_kind_and_refuses_the_wrong_one(self):
        code = "import django, os; os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'imi.settings'); from imi.wsgi import application; print('LOADED')"
        ok = self._start([sys.executable, "-c", code], IMI_ENV="development")
        self.assertIn("LOADED", ok.stdout, ok.stderr[-500:])
        bad = self._start([sys.executable, "-c", code], IMI_ENV="", IMI_DB_KIND="real")
        self.assertNotIn("LOADED", bad.stdout)
        self.assertIn("refusing to start", bad.stderr)


class SeedTests(TestCase):
    def test_seed_invented_refuses_a_real_database(self):
        mark_database("real")
        with mock.patch.dict(os.environ, {"IMI_SEED_PASSWORD": "a-long-typed-password-for-this-run"}):
            with self.assertRaises(CommandError):
                call_command("seed_invented", stdout=io.StringIO())

    def test_seed_invented_marks_an_unmarked_database_invented(self):
        mark_database(None)
        with mock.patch.dict(os.environ, {"IMI_SEED_PASSWORD": "a-long-typed-password-for-this-run"}):
            call_command("seed_invented", stdout=io.StringIO())
        self.assertEqual(current_kind(), "invented")
        self.assertTrue(Person.objects.filter(login_name="insp1").exists())


class FirstAccountNeedsARealDatabaseTests(TestCase):
    def test_first_account_refuses_a_made_up_database(self):
        with self.assertRaises(CommandError):
            call_command("first_account", "--login", "ppool", "--display", "P Pool (invented)", "--role", "imi_manager",
                         "--operator", "Ethan Example", stdout=io.StringIO())
        self.assertFalse(Person.objects.exists())


PEOPLE_OK = ("login_name,display_name,role,abattoir_codes,province\n"
             f"{ID_NO},Thandi Nkosi,inspector,1/25R,\n"
             "jdube,J Dube,inspector,1/25R;1/73R,\n"
             "pbotha,P Botha,rm,,Gauteng\n"
             "ppool,P Pool,imi_manager,,\n"
             "dvet,D Vet,veterinarian,1/73R,\n")
ABATTOIRS_OK = ("code,name,province,species_group,tier,chiller_count,line_species\n"
                "1/73R,Plant Two,Gauteng,red_meat,high,4,Cattle;Sheep\n")


class PilotLoadTests(TestCase):
    def setUp(self):
        mark_database("real")
        Abattoir.objects.create(code="1/25R", name="Plant One", species_group="red_meat", province="Gauteng", tier="high", is_invented=False)
        self.dir = tempfile.mkdtemp()

    def files(self, people=PEOPLE_OK, abattoirs=ABATTOIRS_OK):
        Path(self.dir, "people.csv").write_text(people, encoding="utf-8")
        if abattoirs is not None:
            Path(self.dir, "abattoirs.csv").write_text(abattoirs, encoding="utf-8")
        return self.dir

    def load(self, *extra):
        out = io.StringIO()
        call_command("pilot_load", self.dir, *extra, stdout=out)
        return out.getvalue()

    def test_the_dry_run_checks_and_changes_nothing(self):
        self.files()
        before = (Person.objects.count(), Abattoir.objects.count(), AccountEvent.objects.count())
        out = self.load()
        self.assertIn("Would add 1 abattoir(s) and 5 person(s)", out)
        self.assertIn("DRY RUN", out)
        self.assertEqual(before, (Person.objects.count(), Abattoir.objects.count(), AccountEvent.objects.count()))
        self.assertNotIn(ID_NO, out)

    def test_apply_adds_real_people_with_no_password_and_records_the_file(self):
        self.files()
        out = self.load("--apply", "--operator", "Petrus Example")
        self.assertNotIn(ID_NO, out)
        self.assertEqual(Person.objects.filter(is_invented=False).count(), 5)
        for p in Person.objects.all():
            self.assertFalse(p.user.has_usable_password())
        j = Person.objects.get(login_name="jdube")
        self.assertEqual(sorted(j.assignments.values_list("scope_value", flat=True)), ["1/25R", "1/73R"])
        self.assertEqual(Abattoir.objects.get(code="1/73R").chiller_count, 4)
        pre = AccountEvent.objects.filter(kind="preload")
        self.assertEqual(pre.count(), 5)
        self.assertEqual(len(pre.first().detail["file_sha256"]), 64)
        self.assertIn("Petrus Example", pre.first().actor_note)
        self.assertNotIn(ID_NO, json.dumps(list(AccountEvent.objects.values("detail", "reason", "actor_note"))))

    def test_running_twice_adds_nothing(self):
        self.files()
        self.load("--apply", "--operator", "Petrus Example")
        n = (Person.objects.count(), Assignment.objects.count(), Abattoir.objects.count())
        out = self.load("--apply", "--operator", "Petrus Example")
        self.assertIn("Would add 0 abattoir(s) and 0 person(s)", out)
        self.assertEqual(n, (Person.objects.count(), Assignment.objects.count(), Abattoir.objects.count()))

    def test_every_bad_row_is_named_and_nothing_is_added(self):
        bad_people = ("login_name,display_name,role,abattoir_codes,province\n"
                      "8001015009088,Bad Id,inspector,1/25R,\n"          # line 2: wrong check digit
                      "jdube,J Dube,inspector,,Gauteng\n"               # line 3: inspector above abattoir level
                      "pbotha,P Botha,rm,,Gauteng Province\n"           # line 4: province misspelled
                      "x9,Ghost,inspector,9/99X,\n"                     # line 5: unknown abattoir
                      "jdube,J Dube Again,inspector,1/25R,\n"           # line 6: twice
                      "fake,Fake (invented),inspector,1/25R,\n")        # line 7: made-up name in a real database
        bad_ab = ("code,name,province,species_group,tier,chiller_count,line_species\n"
                  "1/73R,Plant Two,Gauteng,fish,high,4,Cattle\n"
                  "1/74R,Plant Three,Gauteng,red_meat,high,,Cattle\n")
        self.files(bad_people, bad_ab)
        with self.assertRaises(CommandError):
            out = io.StringIO()
            try:
                call_command("pilot_load", self.dir, "--apply", "--operator", "Petrus Example", stdout=out)
            finally:
                text = out.getvalue()
        for needle in ("people.csv line 2", "people.csv line 3", "people.csv line 4", "people.csv line 5", "people.csv line 6",
                       "people.csv line 7", "abattoirs.csv line 2", "abattoirs.csv line 3"):
            self.assertIn(needle, text)
        self.assertNotIn("8001015009088", text)
        self.assertEqual(Person.objects.count(), 0)
        self.assertEqual(Abattoir.objects.count(), 1)

    def test_a_password_or_email_column_refuses_the_file(self):
        self.files("login_name,display_name,role,abattoir_codes,province,password\njdube,J Dube,inspector,1/25R,,secret\n", None)
        with self.assertRaises(CommandError):
            self.load()

    def test_it_refuses_a_made_up_database(self):
        mark_database("invented")
        self.files()
        with self.assertRaises(CommandError):
            self.load()


class RehearsalSettingTests(TestCase):
    def test_the_rehearsal_switch_needs_the_rehearsal_database(self):
        from imi.envconfig import load_settings_values
        good = {"IMI_DB_HOST": "127.0.0.1", "IMI_DB_PORT": "5434", "IMI_DB_USER": "imi_dev", "IMI_DB_PASSWORD": "x",
                "IMI_SECRET_KEY": "k" * 50, "IMI_HTTP_PORT": "3470", "IMI_ENV": "pilot", "IMI_REHEARSAL": "1"}
        self.assertTrue(load_settings_values({**good, "IMI_DB_NAME": "imi_rehearsal"})["IMI_REHEARSAL"])
        for name in ("imi_dev", "imi_practice", "test_imi_dev"):
            with self.subTest(name=name), self.assertRaises(ImproperlyConfigured):
                load_settings_values({**good, "IMI_DB_NAME": name})
