"""Real sign-in, item S1 (design 19 Nov 2026 sections 2.3, 2.4, 2.6, 2.7, 2.13; Louis 19 Nov 2026: passwords first, the login name may
be the person's ID number). Written BEFORE the change; each class failed on 41d25f7.

- Password rules: 10 characters for inspectors and vets, 12 for managers and above; common, all-digit, login-like and name-like
  passwords refused; no forced symbols. PBKDF2 named explicitly.
- Wrong tries: the 15-minute wait per login name is kept; a wait per caller address is added (20 in 15 minutes); never a permanent lock;
  a warning line for the regional manager after 10 wrong tries in a day on an account in his province.
- Phone pass: 90 days at most after the sign-in, even in daily use; switched off (either switch) = refused at once; the phone's sign-out
  cancels its pass and its device.
- An ID number never reaches a log line or the slow-down table in full.
- Secure cookies and https-only settings outside development (checked in a separate process, the way the program really starts).
"""
import datetime
import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from people.models import Assignment, Device, LoginAttempt, LoginSession, Person

from .test_signin import DEV, PW, make_people

ID_NO = "8001015009087"          # an invented ID number that passes the ID number check (a well-known sample number)


def person_with(login, display, role, st, sv):
    p = Person.create_with_user(login, display, password=PW)
    Assignment.objects.create(person=p, role_id=role, scope_type=st, scope_value=sv)
    return p


class PasswordRuleTests(TestCase):
    def setUp(self):
        make_people()
        self.insp = person_with("jdube", "J Dube (invented)", "inspector", "abattoir", "INV-A")
        self.vet = person_with("vetx", "Vet X (invented)", "veterinarian", "abattoir", "INV-A")
        self.rm = Person.objects.get(login_name="rm1")
        self.idp = person_with(ID_NO, "Thandi Nkosi (invented)", "inspector", "abattoir", "INV-A")

    def refused(self, pw, who):
        with self.assertRaises(ValidationError, msg=pw):
            validate_password(pw, user=who.user)

    def accepted(self, pw, who):
        validate_password(pw, user=who.user)

    def test_pbkdf2_is_named_first(self):
        self.assertEqual(settings.PASSWORD_HASHERS[0], "django.contrib.auth.hashers.PBKDF2PasswordHasher")

    def test_inspector_ten_characters_vet_ten_manager_twelve(self):
        self.refused("koei kalf", self.insp)                          # 9
        self.accepted("koei kalwe", self.insp)                        # 10
        self.accepted("koei kalwe", self.vet)
        self.refused("koei kalwe!", self.rm)                          # 11 for a manager
        self.accepted("koei kalwe in die kraal", self.rm)             # a sentence

    def test_common_numeric_login_like_and_name_like_are_refused(self):
        self.refused("password123", self.insp)                        # Django's common list
        self.refused("12345678901", self.insp)                        # digits only
        self.refused("jdube2026xx", self.insp)                        # holds the login name
        self.refused("my name is dube ok", self.insp)                 # holds his own name
        self.accepted("koei kalwe in die kraal", self.insp)           # no capitals, no symbols: fine

    def test_the_id_number_is_never_the_password(self):
        self.refused(ID_NO, self.idp)
        self.refused("my id " + ID_NO, self.idp)
        self.refused("born 800101 in town", self.idp)                 # part of the ID number
        self.accepted("koei kalwe in die kraal", self.idp)

    def test_no_composition_rule_and_no_expiry_setting(self):
        names = [v["NAME"] for v in settings.AUTH_PASSWORD_VALIDATORS]
        self.assertNotIn("PASSWORD_EXPIRY_DAYS", dir(settings))
        self.assertTrue(all("Composition" not in n and "Complexity" not in n for n in names))


@override_settings(**DEV)
class WrongTriesTests(TestCase):
    def setUp(self):
        self.ab, self.insp, self.rm = make_people()

    def login(self, name="insp1", pw=PW, addr=None, remote="127.0.0.1"):
        extra = {"REMOTE_ADDR": remote}
        if addr:
            extra["HTTP_X_FORWARDED_FOR"] = addr
        return self.client.post("/api/v1/auth/login", {"login_name": name, "password": pw, "client": "phone"},
                                content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2", **extra)

    def test_the_wait_per_login_name_is_kept(self):
        for _ in range(5):
            self.assertEqual(self.login(pw="wrong-password-xxxxx").status_code, 401)
        self.assertEqual(self.login().status_code, 429)

    def test_twenty_wrong_tries_from_one_address_slow_that_address_down(self):
        for i in range(20):                                           # 20 different names: the per-name wait never starts
            self.assertEqual(self.login(name=f"nobody{i}", pw="x", addr="203.0.113.5").status_code, 401)
        self.assertEqual(self.login(addr="203.0.113.5").status_code, 429)          # even the right password waits, from there
        self.assertEqual(self.login(addr="198.51.100.20").status_code, 200)        # another address is not touched

    def test_the_forwarded_address_is_believed_only_from_this_server(self):
        for i in range(20):                                           # an outside caller who sends his own X-Forwarded-For header
            self.login(name=f"nobody{i}", pw="x", addr=f"192.0.2.{i}", remote="198.51.100.7")
        self.assertEqual(self.login(remote="198.51.100.7", addr="192.0.2.99").status_code, 429)   # counted under his real address
        self.assertEqual(LoginAttempt.objects.filter(source="198.51.100.7").count(), 20)   # the waited call is not a try

    def test_callers_seen_only_as_this_server_do_not_share_one_address_wait(self):
        for i in range(25):                                           # no forwarded address: never one wait for everybody
            self.login(name=f"nobody{i}", pw="x")
        self.assertEqual(self.login().status_code, 200)

    def test_never_a_permanent_lock(self):
        old = timezone.now() - datetime.timedelta(minutes=16)
        LoginAttempt.objects.bulk_create([LoginAttempt(login_name="insp1", ok=False, at=old, source="203.0.113.9") for _ in range(200)])
        self.assertEqual(self.login(addr="203.0.113.9").status_code, 200)

    def test_wrong_tries_on_an_id_number_are_counted_without_storing_it(self):
        person_with(ID_NO, "Thandi Nkosi (invented)", "inspector", "abattoir", "INV-A")
        with self.assertLogs("imi.auth", level="INFO") as logs:
            for _ in range(5):
                self.assertEqual(self.login(name=ID_NO, pw="wrong-password-xxxxx").status_code, 401)
            self.assertEqual(self.login(name=ID_NO).status_code, 429)
        self.assertNotIn(ID_NO, "\n".join(logs.output))
        self.assertTrue(any("...9087" in line for line in logs.output))
        stored = json.dumps(list(LoginAttempt.objects.values("login_name", "source")))
        self.assertNotIn(ID_NO, stored)
        self.assertNotIn(ID_NO[:6], stored)


@override_settings(**DEV)
class WarningLineTests(TestCase):
    def setUp(self):
        self.ab, self.insp, self.rm = make_people()
        self.rm_s = person_with("rm2", "RM South (invented)", "rm", "province", "PS")

    def fails(self, n, login="insp1", hours_ago=1):
        at = timezone.now() - datetime.timedelta(hours=hours_ago)
        LoginAttempt.objects.bulk_create([LoginAttempt(login_name=login, ok=False, at=at) for _ in range(n)])

    def lines(self, who):
        self.client.force_login(who.user)
        r = self.client.get("/api/v1/manager/accounts/warnings")
        self.assertEqual(r.status_code, 200, r.content[:200])
        return r.json()["lines"]

    def test_ten_wrong_tries_in_a_day_put_one_line_on_the_regional_managers_page(self):
        self.fails(10)
        lines = self.lines(self.rm)
        self.assertEqual([x["display_name"] for x in lines], ["Inspector (invented)"])
        self.assertEqual(lines[0]["wrong_tries_24h"], 10)
        self.assertIn("wrong sign-in tries", lines[0]["text"])

    def test_nine_tries_or_older_tries_give_no_line(self):
        self.fails(9)
        self.fails(5, hours_ago=25)
        self.assertEqual(self.lines(self.rm), [])

    def test_a_regional_manager_of_another_province_does_not_see_the_line(self):
        self.fails(12)
        self.assertEqual(self.lines(self.rm_s), [])

    def test_the_line_shows_only_the_last_four_digits_of_an_id_number(self):
        p = person_with(ID_NO, "Thandi Nkosi (invented)", "inspector", "abattoir", "INV-A")
        from people.ids import attempt_key
        self.fails(11, login=attempt_key(ID_NO))
        lines = self.lines(self.rm)
        self.assertEqual([x["person_id"] for x in lines], [str(p.pk)])
        self.assertEqual(lines[0]["login_hint"], "...9087")
        self.assertNotIn(ID_NO, json.dumps(lines))

    def test_an_inspector_cannot_read_the_lines(self):
        self.client.force_login(self.insp.user)
        self.assertEqual(self.client.get("/api/v1/manager/accounts/warnings").status_code, 403)


@override_settings(**DEV)
class PhonePassTests(TestCase):
    def setUp(self):
        self.ab, self.insp, self.rm = make_people()
        self.start = timezone.now()
        with mock.patch("django.utils.timezone.now", return_value=self.start):
            body = self.client.post("/api/v1/auth/login", {"login_name": "insp1", "password": PW, "client": "phone"},
                                    content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2").json()
        self.tok, self.dev = body["token"], body["device_id"]

    def me(self, **delta):
        with mock.patch("django.utils.timezone.now", return_value=self.start + datetime.timedelta(**delta)):
            return self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {self.tok}", HTTP_X_IMI_PHONE_PAGE="2").status_code

    def test_a_phone_pass_ends_90_days_after_sign_in_even_in_daily_use(self):
        for day in range(1, 90):
            self.assertEqual(self.me(days=day), 200, day)
        self.assertEqual(self.me(days=90, minutes=1), 401)
        s = LoginSession.objects.get(person=self.insp)
        self.assertLessEqual(s.expires_at, s.created_at + datetime.timedelta(days=90))

    def test_switched_off_person_is_refused_at_once(self):
        Person.objects.filter(pk=self.insp.pk).update(active=False)
        self.assertEqual(self.me(), 401)

    def test_switched_off_login_alone_is_refused_at_once(self):
        type(self.insp.user).objects.filter(pk=self.insp.user.pk).update(is_active=False)
        self.assertEqual(self.me(), 401)

    def test_the_phone_sign_out_cancels_the_pass_and_the_device(self):
        r = self.client.post("/api/v1/auth/logout", HTTP_AUTHORIZATION=f"Bearer {self.tok}", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.me(), 401)
        self.assertIsNotNone(Device.objects.get(pk=self.dev).revoked_at)


@override_settings(**DEV)
class WebSessionSwitchOffTests(TestCase):
    def setUp(self):
        self.ab, self.insp, self.rm = make_people()
        r = self.client.post("/api/v1/auth/login", {"login_name": "rm1", "password": PW, "client": "web"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 200)

    def test_person_switched_off_ends_the_office_session_at_once(self):
        self.assertEqual(self.client.get("/api/v1/manager/today").status_code, 200)
        Person.objects.filter(pk=self.rm.pk).update(active=False)
        self.assertEqual(self.client.get("/api/v1/manager/today").status_code, 401)

    def test_login_switched_off_ends_the_office_session_at_once(self):
        type(self.rm.user).objects.filter(pk=self.rm.user.pk).update(is_active=False)
        self.assertEqual(self.client.get("/api/v1/manager/today").status_code, 401)


BACKEND = Path(__file__).resolve().parents[2]


def settings_in_a_new_process(**env):
    """Start Python the way the program starts (settings read from the environment) and print the security settings."""
    code = ("import json, django; django.setup(); from django.conf import settings as s; print(json.dumps({k: getattr(s, k, None) for k in "
            "['SESSION_COOKIE_SECURE','CSRF_COOKIE_SECURE','SECURE_SSL_REDIRECT','SECURE_HSTS_SECONDS','SECURE_PROXY_SSL_HEADER',"
            "'ALLOWED_HOSTS','CSRF_TRUSTED_ORIGINS','SESSION_COOKIE_HTTPONLY','SESSION_COOKIE_SAMESITE','IMI_ENV']}))")
    base = {k: v for k, v in os.environ.items() if k not in ("IMI_ENV", "IMI_PUBLIC_ORIGIN", "IMI_REHEARSAL", "IMI_DB_KIND")}
    r = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), env={**base, "DJANGO_SETTINGS_MODULE": "imi.settings", **env},
                       capture_output=True, text=True, timeout=60)
    return r.returncode, (json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else r.stderr)


class SecureSettingsTests(SimpleTestCase):
    def test_development_stays_on_plain_http_on_this_mac(self):
        rc, s = settings_in_a_new_process(IMI_ENV="development")
        self.assertEqual(rc, 0, s)
        self.assertFalse(s["SESSION_COOKIE_SECURE"])

    def test_pilot_has_secure_cookies_https_only_and_the_one_origin(self):
        rc, s = settings_in_a_new_process(IMI_ENV="pilot", IMI_PUBLIC_ORIGIN="https://imi.example.invalid")
        self.assertEqual(rc, 0, s)
        self.assertTrue(s["SESSION_COOKIE_SECURE"] and s["CSRF_COOKIE_SECURE"] and s["SECURE_SSL_REDIRECT"])
        self.assertGreaterEqual(s["SECURE_HSTS_SECONDS"], 86400)
        self.assertEqual(s["SECURE_PROXY_SSL_HEADER"], ["HTTP_X_FORWARDED_PROTO", "https"])
        self.assertEqual(s["CSRF_TRUSTED_ORIGINS"], ["https://imi.example.invalid"])
        self.assertIn("imi.example.invalid", s["ALLOWED_HOSTS"])
        self.assertTrue(s["SESSION_COOKIE_HTTPONLY"])
        self.assertEqual(s["SESSION_COOKIE_SAMESITE"], "Strict")

    def test_production_is_the_same(self):
        rc, s = settings_in_a_new_process(IMI_ENV="production", IMI_PUBLIC_ORIGIN="https://imi.example.invalid")
        self.assertEqual(rc, 0, s)
        self.assertTrue(s["SESSION_COOKIE_SECURE"] and s["SECURE_SSL_REDIRECT"])

    def test_pilot_refuses_to_start_on_plain_http_or_without_an_address(self):
        for env in ({"IMI_ENV": "pilot"}, {"IMI_ENV": "pilot", "IMI_PUBLIC_ORIGIN": "http://imi.example.invalid"},
                    {"IMI_ENV": "pilot", "IMI_PUBLIC_ORIGIN": "https://"}):
            rc, err = settings_in_a_new_process(**env)
            self.assertNotEqual(rc, 0, env)
            self.assertIn("ImproperlyConfigured", err)

    # The phone-app test site (25 Nov 2026): ONE extra https address the office page may post from, development + invented data only.
    DEV_ORIGINS = ["http://127.0.0.1:3480", "http://127.0.0.1:3481", "http://localhost:3480", "http://127.0.0.1:3500"]

    def test_without_a_demo_origin_development_is_exactly_as_before(self):
        rc, s = settings_in_a_new_process(IMI_ENV="development")
        self.assertEqual(rc, 0, s)
        self.assertEqual(s["CSRF_TRUSTED_ORIGINS"], self.DEV_ORIGINS)

    def test_a_demo_origin_adds_exactly_that_one_https_address(self):
        rc, s = settings_in_a_new_process(IMI_ENV="development", IMI_DB_KIND="invented", IMI_DEMO_ORIGIN="https://imi-test.example.invalid/")
        self.assertEqual(rc, 0, s)
        self.assertEqual(s["CSRF_TRUSTED_ORIGINS"], self.DEV_ORIGINS + ["https://imi-test.example.invalid"])
        self.assertFalse(s["SESSION_COOKIE_SECURE"])           # unchanged: development stays on its own cookie rules
        self.assertNotIn("imi-test.example.invalid", s["ALLOWED_HOSTS"])

    def test_a_demo_origin_is_refused_everywhere_else_or_when_it_is_not_one_plain_https_host(self):
        bad = [{"IMI_ENV": "pilot", "IMI_PUBLIC_ORIGIN": "https://imi.example.invalid", "IMI_DEMO_ORIGIN": "https://imi-test.example.invalid"},
               {"IMI_ENV": "production", "IMI_PUBLIC_ORIGIN": "https://imi.example.invalid", "IMI_DEMO_ORIGIN": "https://imi-test.example.invalid"},
               {"IMI_ENV": "", "IMI_DEMO_ORIGIN": "https://imi-test.example.invalid"},
               {"IMI_ENV": "development", "IMI_DEMO_ORIGIN": "https://imi-test.example.invalid"},                     # database not marked invented
               {"IMI_ENV": "development", "IMI_DB_KIND": "invented", "IMI_DEMO_ORIGIN": "http://imi-test.example.invalid"},
               {"IMI_ENV": "development", "IMI_DB_KIND": "invented", "IMI_DEMO_ORIGIN": "https://imi-test.example.invalid/office"},
               {"IMI_ENV": "development", "IMI_DB_KIND": "invented", "IMI_DEMO_ORIGIN": "https://*.example.invalid"},
               {"IMI_ENV": "development", "IMI_DB_KIND": "invented", "IMI_DEMO_ORIGIN": "https://user:pw@imi-test.example.invalid"},
               {"IMI_ENV": "development", "IMI_DB_KIND": "invented", "IMI_DEMO_ORIGIN": "https://localhost"},
               {"IMI_ENV": "development", "IMI_DB_KIND": "invented", "IMI_DEMO_ORIGIN": "https://"}]
        for env in bad:
            rc, err = settings_in_a_new_process(**env)
            self.assertNotEqual(rc, 0, env)
            self.assertIn("ImproperlyConfigured", err)

    def test_an_unknown_env_value_is_refused(self):
        rc, err = settings_in_a_new_process(IMI_ENV="staging")
        self.assertNotEqual(rc, 0)
        self.assertIn("IMI_ENV", err)

    def test_the_rehearsal_switch_works_only_on_the_rehearsal_database(self):
        rc, err = settings_in_a_new_process(IMI_ENV="pilot", IMI_REHEARSAL="1", IMI_DB_NAME="imi_dev")
        self.assertNotEqual(rc, 0)
        self.assertIn("IMI_REHEARSAL", err)
        rc, s = settings_in_a_new_process(IMI_ENV="pilot", IMI_REHEARSAL="1", IMI_DB_NAME="imi_rehearsal")
        self.assertEqual(rc, 0, s)
        self.assertFalse(s["SECURE_SSL_REDIRECT"])                    # plain http on this Mac only, said out loud in the settings


class NothingSecretInTheLogTests(TestCase):
    @override_settings(**DEV)
    def test_no_password_reaches_a_log_line(self):
        make_people()
        with self.assertLogs("imi.auth", level="INFO") as logs:
            logging.getLogger("imi.auth").info("marker")
            self.client.post("/api/v1/auth/login", {"login_name": "insp1", "password": "wrong-password-zz", "client": "phone"},
                             content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
            self.client.post("/api/v1/auth/login", {"login_name": "insp1", "password": PW, "client": "phone"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        text = "\n".join(logs.output)
        self.assertNotIn(PW, text)
        self.assertNotIn("wrong-password-zz", text)
