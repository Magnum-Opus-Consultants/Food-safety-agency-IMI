"""Item 6: development sign-in, sessions (phone token, web cookie), deny by default, the scope filter."""
import datetime
import hashlib

from django.test import TestCase, override_settings
from django.utils import timezone

from people.models import Abattoir, Assignment, Device, LoginAttempt, LoginSession, Person

PW = "a-long-test-password-typed-for-this-run"
DEV = {"IMI_ENV": "development"}


def make_people():
    a = Abattoir.objects.create(code="INV-A", name="A (invented)", species_group="red_meat", province="PN", tier="low")
    Abattoir.objects.create(code="INV-C", name="C (invented)", species_group="red_meat", province="PS", tier="low")
    insp = Person.create_with_user("insp1", "Inspector (invented)", password=PW)
    Assignment.objects.create(person=insp, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
    rm = Person.create_with_user("rm1", "RM (invented)", password=PW)
    Assignment.objects.create(person=rm, role_id="rm", scope_type="province", scope_value="PN")
    return a, insp, rm


@override_settings(**DEV)
class SignInTests(TestCase):
    def setUp(self):
        self.ab, self.insp, self.rm = make_people()

    def login(self, name="insp1", pw=PW, client="phone", **extra):
        return self.client.post("/api/v1/auth/login", {"login_name": name, "password": pw, "client": client, **extra}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")

    def test_phone_sign_in_gives_a_token_and_registers_the_phone(self):
        r = self.login(device_label="test phone")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertGreaterEqual(len(body["token"]), 40)
        dev = Device.objects.get(pk=body["device_id"])
        self.assertEqual(dev.person, self.insp)
        s = LoginSession.objects.get(person=self.insp)
        self.assertEqual(s.token_hash, hashlib.sha256(body["token"].encode()).hexdigest())   # only the hash is stored
        self.assertNotIn(body["token"], str(list(LoginSession.objects.values())))
        self.assertGreater(s.expires_at, timezone.now() + datetime.timedelta(days=29))       # phone: 30 days

    def test_the_token_opens_the_api_and_me_shows_the_person(self):
        tok = self.login().json()["token"]
        me = self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {tok}", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["login_hint"], "insp1")           # fix batch 7: the hint only, never login_name
        self.assertIn("sync.morning", me.json()["permissions"])
        self.assertNotIn("password", str(me.json()).lower())

    def test_a_wrong_password_is_refused_without_saying_which_part_was_wrong(self):
        r1, r2 = self.login(pw="wrong-password-xxxxx"), self.login(name="nobody")
        self.assertEqual((r1.status_code, r2.status_code), (401, 401))
        self.assertEqual(r1.json(), r2.json())

    def test_five_wrong_tries_slow_the_login_down(self):
        for _ in range(5):
            self.assertEqual(self.login(pw="wrong-password-xxxxx").status_code, 401)
        self.assertEqual(self.login().status_code, 429)          # even the right password waits
        self.assertEqual(LoginAttempt.objects.filter(login_name="insp1", ok=False).count(), 5)

    def test_wrong_tries_older_than_15_minutes_do_not_count(self):
        old = timezone.now() - datetime.timedelta(minutes=16)
        for _ in range(5):
            LoginAttempt.objects.create(login_name="insp1", ok=False, at=old)
        self.assertEqual(self.login().status_code, 200)

    def test_logout_revokes_the_token_at_once(self):
        tok = self.login().json()["token"]
        self.assertEqual(self.client.post("/api/v1/auth/logout", HTTP_AUTHORIZATION=f"Bearer {tok}", HTTP_X_IMI_PHONE_PAGE="2").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {tok}", HTTP_X_IMI_PHONE_PAGE="2").status_code, 401)

    def test_a_lost_phone_is_cut_off_by_revoking_its_device(self):
        body = self.login().json()
        Device.objects.filter(pk=body["device_id"]).update(revoked_at=timezone.now())
        self.assertEqual(self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {body['token']}", HTTP_X_IMI_PHONE_PAGE="2").status_code, 401)

    def test_an_expired_token_is_refused(self):
        body = self.login().json()
        LoginSession.objects.update(expires_at=timezone.now() - datetime.timedelta(seconds=1))
        self.assertEqual(self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {body['token']}", HTTP_X_IMI_PHONE_PAGE="2").status_code, 401)

    def test_a_made_up_token_is_refused(self):
        self.assertEqual(self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION="Bearer " + "x" * 43, HTTP_X_IMI_PHONE_PAGE="2").status_code, 401)

    def test_a_switched_off_person_cannot_sign_in(self):
        Person.objects.filter(pk=self.insp.pk).update(active=False)
        self.assertEqual(self.login().status_code, 401)

    def test_web_sign_in_sets_an_httponly_strict_cookie_and_no_token(self):
        r = self.login(name="rm1", client="web")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("token", r.json())
        c = r.cookies["sessionid"]
        self.assertTrue(c["httponly"])
        self.assertEqual(c["samesite"], "Strict")
        self.assertEqual(self.client.get("/api/v1/auth/me").json()["login_hint"], "rm1")

    def test_web_session_ends_after_30_idle_minutes(self):
        self.login(name="rm1", client="web")
        s = self.client.session
        s["imi_last_seen"] = (timezone.now() - datetime.timedelta(minutes=31)).timestamp()
        s.save()
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 401)

    def test_sign_in_is_refused_when_a_real_row_exists(self):
        from .kinds import wrong_kind_allowed           # real sign-in S5: the database refuses this row; forced in to test the second lock
        with wrong_kind_allowed():
            Abattoir.objects.create(code="REAL", name="Not invented", species_group="red_meat", province="P", tier="low", is_invented=False)
        self.assertEqual(self.login().status_code, 503)

    @override_settings(IMI_ENV="")
    def test_development_sign_in_is_off_unless_the_setting_says_development(self):
        self.assertEqual(self.login().status_code, 503)

    def test_unknown_fields_are_refused(self):
        self.assertEqual(self.login(admin=True).status_code, 422)


@override_settings(**DEV)
class ScopeFilterTests(TestCase):
    def setUp(self):
        self.ab, self.insp, self.rm = make_people()
        self.tok = self.client.post("/api/v1/auth/login", {"login_name": "insp1", "password": PW, "client": "phone"},
                                    content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2").json()["token"]

    def test_setup_lists_only_the_abattoirs_in_scope(self):
        r = self.client.get("/api/v1/setup", HTTP_AUTHORIZATION=f"Bearer {self.tok}", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([a["code"] for a in r.json()["abattoirs"]], ["INV-A"])
        self.assertEqual(r.json()["abattoirs"][0]["chiller_count"], 2)

    def test_a_person_with_no_role_gets_nothing(self):
        Person.create_with_user("norole", "No role (invented)", password=PW)
        # Changed on purpose by decision D5 (13 Nov 2026): a person with no inspector's permission gets no phone token at all
        # (before: a token that then got 403 on every route). The web sign-in is still allowed and still gets 403 on every route.
        r = self.client.post("/api/v1/auth/login", {"login_name": "norole", "password": PW, "client": "phone"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 403)
        self.client.post("/api/v1/auth/login", {"login_name": "norole", "password": PW, "client": "web"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(self.client.get("/api/v1/setup").status_code, 403)
