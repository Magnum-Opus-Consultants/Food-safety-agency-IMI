"""Real sign-in, item S4: the first-account command (design 2.10; Louis 19 Nov 2026). Written BEFORE the command existed."""
import io
import json
import os
import re
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from people.models import AccountEvent, Person, SetupCode

from .kinds import mark_database

ID_NO = "8001015009087"
CODE_RE = re.compile(r"([ABCDEFGHJKMNPQRSTUVWXYZ23456789]{4}-[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{4})")


class FirstAccountTests(TestCase):
    """S5 (changed on purpose): the first account goes into a database marked REAL only, so each test marks its own copy real."""
    DISPLAY = "P Pool"

    def setUp(self):
        mark_database("real")

    def run_cmd(self, *args, typed=None):
        out = io.StringIO()
        with mock.patch("builtins.input", return_value=typed if typed is not None else "unused") as asked:
            call_command("first_account", *args, stdout=out)
        return out.getvalue(), asked

    def args(self, **kw):
        a = {"--login": "ppool", "--display": self.DISPLAY, "--role": "imi_manager", "--operator": "Ethan Example (invented)", **kw}
        out = []
        for k, v in a.items():
            if v is None:
                continue
            out += [k] if v is True else [k, v]
        return out

    def test_it_makes_the_account_with_no_password_and_shows_one_code_once(self):
        out, _ = self.run_cmd(*self.args())
        p = Person.objects.get(login_name="ppool")
        self.assertFalse(p.user.has_usable_password())
        self.assertEqual([(a.role_id, a.scope_type) for a in p.assignments.all()], [("imi_manager", "national")])
        codes = CODE_RE.findall(out)
        self.assertEqual(len(codes), 1, out)
        self.assertEqual(SetupCode.objects.filter(person=p, used_at__isnull=True).count(), 1)
        self.assertNotRegex(out.lower(), r"password\s*[:=]")
        self.assertIn("Petrus", out)
        self.assertIn("Louis", out)
        self.assertIn("never kept on this server".lower(), out.lower())

    def test_the_operator_is_asked_for_and_an_empty_name_is_refused(self):
        with self.assertRaises(CommandError):
            self.run_cmd(*self.args(**{"--operator": None}), typed="   ")
        with self.assertRaises(CommandError):
            self.run_cmd(*self.args(**{"--operator": ""}))
        self.assertFalse(Person.objects.exists())
        out, asked = self.run_cmd(*self.args(**{"--operator": None}), typed="Ethan Example (invented)")
        self.assertTrue(asked.called)
        ev = AccountEvent.objects.filter(kind="first_account").get()
        self.assertEqual(ev.detail["operator"], "Ethan Example (invented)")
        self.assertIn("Ethan Example (invented)", ev.actor_note)
        self.assertIsNone(ev.actor_id)

    def test_it_refuses_when_an_account_exists_unless_additional_with_a_reason(self):
        Person.create_with_user("someone", "Someone", password=None, is_invented=False)
        with self.assertRaises(CommandError):
            self.run_cmd(*self.args())
        with self.assertRaises(CommandError):
            self.run_cmd(*self.args(**{"--additional": True}))
        out, _ = self.run_cmd(*self.args(**{"--additional": True, "--reason": "Head office account by hand (test)", "--role": "ho",
                                            "--login": "hoff", "--display": "H Off"}))
        self.assertTrue(Person.objects.filter(login_name="hoff").exists())

    def test_a_second_run_is_refused(self):
        self.run_cmd(*self.args())
        with self.assertRaises(CommandError):
            self.run_cmd(*self.args(**{"--login": "other", "--display": "Other"}))

    def test_the_first_role_must_be_able_to_make_the_others(self):
        with self.assertRaises((CommandError, SystemExit)):
            self.run_cmd(*self.args(**{"--role": "inspector"}))
        with self.assertRaises(CommandError):
            self.run_cmd(*self.args(**{"--role": "ho"}))

    def test_an_id_number_login_is_shown_only_by_its_last_four_digits(self):
        out, _ = self.run_cmd(*self.args(**{"--login": ID_NO}))
        self.assertNotIn(ID_NO, out)
        self.assertIn("...9087", out)
        self.assertNotIn(ID_NO, json.dumps(list(AccountEvent.objects.values("detail", "actor_note", "reason"))))

    def test_the_history_shows_first_account_and_the_code_given(self):
        self.run_cmd(*self.args())
        p = Person.objects.get(login_name="ppool")
        kinds = [e.kind for e in AccountEvent.objects.filter(subject_id=p.pk).order_by("event_no")]
        for k in ("created", "role_given", "first_account", "setup_code_given"):
            self.assertIn(k, kinds)

    @override_settings(IMI_ENV="pilot")
    def test_the_person_sets_his_own_password_with_the_code(self):
        out, _ = self.run_cmd(*self.args())
        code = CODE_RE.findall(out)[0]
        r = self.client.post("/api/v1/auth/setup-code", {"login_name": "ppool", "code": code, "new_password": "koei kalwe in die kraal",
                                                          "client": "web"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(self.client.get("/api/v1/auth/me").json()["roles"], ["imi_manager"])

    def test_nothing_is_written_to_a_file(self):
        base = Path(settings.BASE_DIR)

        def snap():
            files = list(base.iterdir()) + list((base / "people").iterdir()) + list(Path.cwd().iterdir())
            return {f: f.stat().st_mtime for f in files if f.name != "__pycache__" and not f.name.startswith(".")}
        before = snap()
        self.run_cmd(*self.args())
        after = snap()
        self.assertEqual(set(before), set(after))
        self.assertEqual(before, after)
