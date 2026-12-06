"""Fix batch 8 (Fable read-only re-check of fix batch 7, 23 Nov 2026). Written BEFORE the change; failed on 57b1500.

P2-A: a phone still running the OLDER phone page (its saved copy, opened with no signal, or a tab left open across the update) must not
sign in or use a phone pass: since batch 7 the server no longer sends login_name, and the older page then treats every unsent message
on the phone as its own. The NEW page sends the mark X-IMI-Phone-Page: 2 on every call; without it the phone sign-in, the phone set-up
code and every call with a phone pass are refused with code client_too_old and "open this page again with signal". The office page
(web sign-in and session) is not touched. Invented data only.
"""
from django.test import TestCase, override_settings

from people.models import Assignment, LoginSession, Person, SetupCode
from people.setupcodes import issue_code

from .test_signin import DEV, PW, make_people

MARK = {"HTTP_X_IMI_PHONE_PAGE": "2"}
TOO_OLD = "open this page again with signal"


@override_settings(**DEV)
class P2AOlderPhonePageRefusedTests(TestCase):
    def setUp(self):
        self.ab, self.insp, self.rm = make_people()

    def login(self, client="phone", **extra):
        return self.client.post("/api/v1/auth/login", {"login_name": "insp1", "password": PW, "client": client},
                                content_type="application/json", **extra)

    def assert_too_old(self, r, status):
        self.assertEqual(r.status_code, status, r.content[:200])
        self.assertEqual(r.json().get("code"), "client_too_old")
        self.assertIn(TOO_OLD, r.json().get("detail", "").lower())

    def test_the_phone_sign_in_without_the_mark_is_refused_and_makes_no_pass(self):
        self.assert_too_old(self.login(), 426)
        self.assertFalse(LoginSession.objects.exists())
        self.assertEqual(self.login(**MARK).status_code, 200)

    def test_an_older_mark_is_refused_too(self):
        self.assert_too_old(self.login(HTTP_X_IMI_PHONE_PAGE="1"), 426)

    def test_the_office_sign_in_needs_no_mark(self):
        self.assertEqual(self.login(client="web").status_code, 200)

    def test_every_call_with_a_phone_pass_needs_the_mark(self):
        tok = self.login(**MARK).json()["token"]
        auth = {"HTTP_AUTHORIZATION": f"Bearer {tok}"}
        self.assertEqual(self.client.get("/api/v1/auth/me", **auth, **MARK).status_code, 200)
        for path in ("auth/me", "setup", "open-days", "me/notifications"):
            self.assert_too_old(self.client.get(f"/api/v1/{path}", **auth), 401)
        self.assert_too_old(self.client.post("/api/v1/sync", {"device_id": "x", "messages": []}, content_type="application/json", **auth), 401)
        # the pass itself is not cancelled: the new page goes on with it
        self.assertEqual(self.client.get("/api/v1/setup", **auth, **MARK).status_code, 200)

    def test_the_phone_set_up_code_without_the_mark_is_refused_and_the_code_is_kept(self):
        shown, row = issue_code(self.insp, issued_by=self.rm, reason="First sign-in (test)")
        body = {"login_name": "insp1", "code": shown, "new_password": "koei kalwe in die kraal", "client": "phone"}
        self.assert_too_old(self.client.post("/api/v1/auth/setup-code", body, content_type="application/json"), 426)
        self.assertIsNone(SetupCode.objects.get(pk=row.pk).used_at)
        self.assertEqual(self.client.post("/api/v1/auth/setup-code", body, content_type="application/json", **MARK).status_code, 200)
