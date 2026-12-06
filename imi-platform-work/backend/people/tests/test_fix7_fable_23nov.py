"""Fix batch 7 (Fable read-only review of 23 Nov 2026, real sign-in back end). Each class was written BEFORE its change and failed on
5f4b548 (or the commit before its own). Invented data only: the ID number below is a well-known sample number, not a person's.

- P2-1: the phone is never sent the full login name (an ID number) in the sign-in answer, auth/me or the set-up; login_hint and
  person_id are.
- P2-2: an ID number typed with spaces or dashes signs the person in (normalised before the look-up); a typed name with 6 or more
  digits anywhere is masked in every log line and kept only as a fingerprint in the wrong-tries table; a name that is not a login-name
  shape is never logged or stored as typed. The checks never print the ID number (a failing assertion would put it in the output).
- P3-2: a password holding part of the ID number with dots, dashes or other signs between the digits ("80.01.01 koei") is refused.
- P3-5: switching a person off cancels his live set-up code (switching him on again within 24 hours does not revive it).
- P3-1: first_account asks for the login name (hidden, twice) when --login is left out, so an ID number never lands in the shell
  history; --login still works.
- P3-9: an id taken from the URL of an accounts route must be plain ASCII digits (or an ASCII uuid): odd Unicode digits give 404, never
  a 500 and never a match.
"""
import io
import json
import logging
import re
import tempfile
from pathlib import Path

from django.core.management import call_command

from django.test import TestCase, override_settings

from people.models import Abattoir, AccountEvent, Assignment, LoginAttempt, Person, SetupCode

from .test_s2_account_management import World
from .test_signin import DEV, PW, make_people

ID_NO = "8001015009087"          # invented (a well-known sample number that passes the ID number check)


def person_with(login, display, role, st, sv):
    p = Person.create_with_user(login, display, password=PW)
    Assignment.objects.create(person=p, role_id=role, scope_type=st, scope_value=sv)
    return p


@override_settings(**DEV)
class P21NoLoginNameToThePhoneTests(TestCase):
    def setUp(self):
        make_people()
        self.idp = person_with(ID_NO, "Thandi Nkosi (invented)", "inspector", "abattoir", "INV-A")

    def login(self, name, client="phone"):
        return self.client.post("/api/v1/auth/login", {"login_name": name, "password": PW, "client": client},
                                content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")

    def assert_no_login(self, body, hint):
        text = json.dumps(body)
        # never assertNotIn(ID_NO, text): its failure message would print the whole answer, ID number and all
        self.assertFalse("login_name" in text, "the answer carries a login_name field")
        self.assertFalse(ID_NO in text or ID_NO[:6] in text, "the answer carries the ID number (or part of it)")
        self.assertEqual(body["login_hint"], hint)
        self.assertEqual(body["person_id"], str(self.idp.person_id))

    def test_the_phone_sign_in_answer_me_and_setup_never_carry_the_id_number(self):
        r = self.login(ID_NO)
        self.assertEqual(r.status_code, 200, r.content[:200])
        self.assert_no_login({k: v for k, v in r.json().items() if k not in ("token", "device_id")}, "...9087")
        tok = r.json()["token"]
        me = self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {tok}", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(me.status_code, 200)
        self.assert_no_login(me.json(), "...9087")
        su = self.client.get("/api/v1/setup", HTTP_AUTHORIZATION=f"Bearer {tok}", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(su.status_code, 200)
        self.assert_no_login(su.json()["person"], "...9087")

    def test_an_ordinary_login_name_is_given_only_as_the_hint(self):
        r = self.login("rm1", client="web")
        self.assertEqual(r.status_code, 200)
        self.assertFalse("login_name" in r.json(), "the sign-in answer carries login_name")
        me = self.client.get("/api/v1/auth/me").json()
        self.assertFalse("login_name" in me, "auth/me carries login_name")
        self.assertEqual(me["login_hint"], "rm1")


ID_WINDOWS = [ID_NO[i:i + 4] for i in range(len(ID_NO) - 4)]        # every 4 digits in a row of the ID number except the last 4


def leaks(text):
    """True when the text holds any run of the ID number's digits beyond its last 4 (fingerprints, hex, are taken out first)."""
    t = re.sub(r"#[0-9a-f]+", "", text or "")
    t = re.sub(r"\b(?=[0-9a-f]*[a-f])[0-9a-f]{32,}\b", "", t)          # file checksums (sha256 hex) printed by the commands
    groups = [re.sub(r"[\s.-]", "", g) for g in re.findall(r"\d+(?:[\s.-]+\d+)*", t)]     # digits typed with spaces, dots, dashes
    return any(w in g for g in groups for w in ID_WINDOWS)


@override_settings(**DEV)
class P22TypedIdNumberTests(TestCase):
    SPACED = ("8001 0150 0908 7", "8001-0150-0908-7", " 8001 0150-09087 ", "800101 5009 087")

    def setUp(self):
        make_people()
        self.idp = person_with(ID_NO, "Thandi Nkosi (invented)", "inspector", "abattoir", "INV-A")

    def login(self, name, pw=PW):
        return self.client.post("/api/v1/auth/login", {"login_name": name, "password": pw, "client": "phone"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")

    def captured(self, fn):
        with self.assertLogs(None, level="DEBUG") as logs:
            logging.getLogger("imi.auth").info("start of the capture")
            fn()
        return logs.output

    def test_an_id_number_typed_with_spaces_or_dashes_signs_the_person_in(self):
        for typed in self.SPACED:
            r = self.login(typed)
            self.assertEqual(r.status_code, 200, f"variant {self.SPACED.index(typed)} refused")
            self.assertEqual(r.json()["person_id"], str(self.idp.person_id))

    def test_a_wrong_sign_in_with_a_spaced_id_logs_and_stores_no_run_of_its_digits(self):
        out = self.captured(lambda: [self.assertEqual(self.login(t, pw="wrong-password-xxxxx").status_code, 401) for t in self.SPACED])
        self.assertFalse(any(leaks(line) for line in out), "a log line holds a run of the ID number")
        self.assertTrue(any("...9087" in line for line in out))
        rows = list(LoginAttempt.objects.values_list("login_name", flat=True))
        self.assertEqual(len(rows), len(self.SPACED))
        self.assertFalse(any(leaks(r) for r in rows), "the wrong-tries table holds a run of the ID number")
        self.assertEqual(len(set(rows)), 1, "every way of typing the ID number counts against the same name")
        self.assertTrue(rows[0].startswith("#"))

    def test_spaced_and_plain_wrong_tries_share_one_wait(self):
        for t in self.SPACED + ("8001 0150 0908 7",):
            self.login(t, pw="wrong-password-xxxxx")
        self.assertEqual(self.login(ID_NO).status_code, 429)

    def test_digits_anywhere_in_a_typed_name_are_masked_and_fingerprinted(self):
        names = ("x8001015009087", "8001015009087abc", "a8b0c0d1e0f1g5h0i0j9k0l8m7", "insp-8001-0150-0908-7")
        out = self.captured(lambda: [self.login(n, pw="wrong-password-xxxxx") for n in names])
        self.assertFalse(any(leaks(line) for line in out), "a log line holds a run of the ID number")
        joined = "\n".join(out)
        self.assertFalse(any(n.lower() in joined.lower() for n in names), "a typed name with the ID digits in it was logged as typed")
        rows = list(LoginAttempt.objects.values_list("login_name", flat=True))
        self.assertEqual(len(rows), len(names))
        self.assertFalse(any(n.lower() in rows for n in names), "a typed name with the ID digits in it was stored as typed")
        self.assertTrue(all(r.startswith("#") for r in rows))
        self.assertFalse(any(leaks(r) for r in rows))

    def test_a_name_that_is_not_a_login_name_shape_is_never_logged_or_stored_as_typed(self):
        names = ("8001 0150 0908 7x", "thandi nkosi", "8001/0150/0908/7")
        out = self.captured(lambda: [self.login(n, pw="wrong-password-xxxxx") for n in names])
        joined = "\n".join(out)
        self.assertFalse(leaks(joined))
        self.assertFalse("thandi nkosi" in joined, "a typed name that is not a login name was logged as typed")
        rows = list(LoginAttempt.objects.values_list("login_name", flat=True))
        self.assertTrue(all(r.startswith("#") for r in rows), "only fingerprints are stored for such names")
        self.assertFalse("thandi nkosi" in rows)

    def test_the_set_up_code_door_does_the_same(self):
        from people.setupcodes import issue_code
        rm = Person.objects.get(login_name="rm1")
        shown, _ = issue_code(self.idp, issued_by=rm, reason="First sign-in (test)")
        use = lambda name, code: self.client.post("/api/v1/auth/setup-code", {"login_name": name, "code": code,  # noqa: E731
                                                  "new_password": "koei kalwe in die kraal", "client": "phone"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        out = self.captured(lambda: self.assertEqual(use("8001 0150-0908 7", "AAAA-AAAA").status_code, 401))
        self.assertFalse(any(leaks(line) for line in out))
        self.assertFalse(any(leaks(r) for r in LoginAttempt.objects.values_list("login_name", flat=True)))
        self.assertEqual(use("8001 0150-0908 7", shown).status_code, 200)

    def test_mask_login_rules(self):
        from people.ids import attempt_key, mask_login, normalise_login
        self.assertEqual(mask_login(ID_NO), "...9087")
        self.assertFalse(leaks(mask_login("8001 0150 0908 7")))                 # not a login-name shape as typed: fingerprint + last 4
        self.assertTrue(mask_login("8001 0150 0908 7").endswith("(...9087)"))
        self.assertTrue(mask_login("a8b0c0d1e0f1g5h0i0j9k0l8m7").startswith("..."))
        self.assertFalse(leaks(mask_login("8001 0150 0908 7x")))
        self.assertTrue(mask_login("thandi nkosi").startswith("#"))
        self.assertEqual(mask_login("insp1"), "insp1")
        self.assertEqual(normalise_login(" 8001 0150-0908 7 "), ID_NO)
        self.assertEqual(normalise_login(" J-Dube "), "j-dube")
        self.assertEqual(attempt_key("8001 0150 0908 7"), attempt_key(ID_NO))


class P22PilotLoadTests(TestCase):
    def setUp(self):
        from .kinds import mark_database
        mark_database("real")
        Abattoir.objects.create(code="1/25R", name="Plant One", species_group="red_meat", province="Gauteng", tier="high", is_invented=False)
        self.dir = tempfile.mkdtemp()

    def test_a_spaced_id_number_in_the_file_is_loaded_as_the_id_number_and_never_printed(self):
        Path(self.dir, "people.csv").write_text("login_name,display_name,role,abattoir_codes,province\n"
                                                "8001 0150 0908 7,Thandi Nkosi,inspector,1/25R,\n"
                                                "8001-0150-0908-8,Bad Id,inspector,1/25R,\n", encoding="utf-8")
        out = io.StringIO()
        with self.assertRaises(Exception):
            call_command("pilot_load", self.dir, stdout=out)          # line 3: wrong check digit
        text = out.getvalue()
        self.assertFalse(leaks(text) or "0150-0908" in text, "the command printed a run of the ID number")
        self.assertIn("people.csv line 3", text)
        Path(self.dir, "people.csv").write_text("login_name,display_name,role,abattoir_codes,province\n"
                                                "8001 0150 0908 7,Thandi Nkosi,inspector,1/25R,\n", encoding="utf-8")
        out = io.StringIO()
        call_command("pilot_load", self.dir, "--apply", "--operator", "Petrus Example", stdout=out)
        self.assertFalse(leaks(out.getvalue()))
        self.assertTrue(Person.objects.filter(login_name=ID_NO).exists(), "the person is loaded under the ID number itself")


class P32PasswordIdPartTests(TestCase):
    def setUp(self):
        make_people()
        self.idp = person_with(ID_NO, "Thandi Nkosi (invented)", "inspector", "abattoir", "INV-A")
        self.insp = Person.objects.get(login_name="insp1")

    def refused(self, pw, who):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError
        try:
            validate_password(pw, user=who.user)
        except ValidationError:
            return True
        return False

    def test_an_id_part_with_dots_dashes_or_signs_between_the_digits_is_refused(self):
        for i, pw in enumerate(("80.01.01 koei kalwe", "koei 80-01-01 kalwe", "koei kalwe 8/0/0/1/0/1", "800 koei 101 kalwe in die kraal",
                                "15.00.9087 koei kalwe")):
            self.assertTrue(self.refused(pw, self.idp), f"password {i} was accepted")

    def test_digits_in_a_password_are_still_fine_when_the_login_is_no_id_number(self):
        self.assertFalse(self.refused("koei 80.01.01 kalwe", self.insp))
        self.assertFalse(self.refused("koei kalwe 2026 in die kraal", self.idp))     # digits that are no part of the ID number


@override_settings(**DEV)
class P35SwitchOffCancelsTheCodeTests(World):
    def test_switch_off_cancels_the_live_code_and_switch_on_does_not_revive_it(self):
        code = self.post(self.rm_n, f"{self.insp_a.pk}/setup-code", {"reason": "First sign-in (test)"}).json()["code"]
        self.assertEqual(self.off(self.rm_n, self.insp_a, reason="Left FSA (test)").status_code, 200)
        row = SetupCode.objects.get(person=self.insp_a)
        self.assertIsNotNone(row.cancelled_at, "the live code was left standing at switch-off")
        line = AccountEvent.objects.filter(subject_id=self.insp_a.pk, kind="setup_code_cancelled").order_by("-event_no").first()
        self.assertIsNotNone(line, "no history line says the code was cancelled")
        self.assertEqual(line.reason, "Left FSA (test)")
        self.assertEqual(self.post(self.rm_n, f"{self.insp_a.pk}/switch-on", {"reason": "Back (test)"}).status_code, 200)
        r = self.client.post("/api/v1/auth/setup-code", {"login_name": "insp-a", "code": code, "new_password": "koei kalwe in die kraal",
                                                         "client": "phone"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 401)
        self.assertFalse(self.client.get(f"/api/v1/manager/accounts/{self.insp_a.pk}").json()["setup_code"]["live"])

    def test_switch_off_with_no_live_code_still_works(self):
        self.assertEqual(self.off(self.rm_n, self.insp_a).status_code, 200)
        self.assertFalse(AccountEvent.objects.filter(subject_id=self.insp_a.pk, kind="setup_code_cancelled").exists())


class P31FirstAccountAsksForTheLoginTests(TestCase):
    def setUp(self):
        from .kinds import mark_database
        mark_database("real")

    def run_cmd(self, typed_logins, *extra):
        from unittest import mock
        out = io.StringIO()
        answers = iter(typed_logins)
        with mock.patch("getpass.getpass", side_effect=lambda prompt="": next(answers)) as hidden, \
                mock.patch("builtins.input", return_value="unused"):
            call_command("first_account", "--display", "P Pool", "--role", "imi_manager", "--operator", "Ethan Example (invented)",
                         *extra, stdout=out)
        return out.getvalue(), hidden

    def test_left_out_the_login_is_asked_for_hidden_twice_and_normalised(self):
        out, hidden = self.run_cmd(["8001 0150 0908 7", "8001-0150-0908-7"])
        self.assertEqual(hidden.call_count, 2)
        self.assertTrue(Person.objects.filter(login_name=ID_NO).exists())
        self.assertFalse(leaks(out), "the command printed a run of the ID number")
        self.assertIn("...9087", out)

    def test_two_different_answers_are_refused_and_nothing_is_made(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            self.run_cmd(["8001015009087", "8001015009088"])
        self.assertFalse(Person.objects.exists())

    def test_login_given_as_an_option_still_works(self):
        out, hidden = self.run_cmd([], "--login", "ppool")
        self.assertEqual(hidden.call_count, 0)
        self.assertTrue(Person.objects.filter(login_name="ppool").exists())


ARABIC = str.maketrans("0123456789", "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669")


@override_settings(**DEV)
class P39AsciiIdsInTheUrlTests(World):
    def test_an_assignment_id_of_odd_unicode_digits_gives_404(self):
        a = Assignment.objects.filter(person=self.insp_a).first()
        for odd in ("\u00b2", str(a.pk).translate(ARABIC), "\u0661\u00b2"):
            r = self.post(self.rm_n, f"{self.insp_a.pk}/roles/{odd}/end", {"reason": "Moved (test)"})
            self.assertEqual(r.status_code, 404, f"odd id {odd!a}")
        self.assertIsNone(Assignment.objects.get(pk=a.pk).valid_to)
        self.assertEqual(self.post(self.rm_n, f"{self.insp_a.pk}/roles/{a.pk}/end", {"reason": "Moved (test)"}).status_code, 200)

    def test_a_person_id_with_odd_unicode_digits_finds_nobody(self):
        odd = str(self.insp_a.pk).translate(ARABIC)
        if odd == str(self.insp_a.pk):
            odd = "\u0661" + odd[1:]
        self.as_(self.rm_n)
        self.assertEqual(self.client.get(f"/api/v1/manager/accounts/{odd}").status_code, 404)
        self.assertEqual(self.post(self.rm_n, f"{odd}/switch-off", {"reason": "Left (test)"}).status_code, 404)
        self.assertTrue(Person.objects.get(pk=self.insp_a.pk).active)

    def test_a_device_id_with_odd_unicode_digits_finds_no_phone(self):
        from people.auth import new_phone_session
        dev, _ = new_phone_session(self.insp_a, "test phone")
        odd = str(dev.device_id).translate(ARABIC)
        if odd == str(dev.device_id):
            odd = "\u0661" + odd[1:]
        self.assertEqual(self.post(self.rm_n, f"{self.insp_a.pk}/phones/{odd}/cancel", {"reason": "Lost (test)"}).status_code, 404)
