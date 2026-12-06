"""Review finding F-S7 (13 Nov 2026): the manager page's sign-in never ended while the page was in use (or just open).
Written before the fix; failed.

Design section 6: manager sessions last 8 hours at most, 30 minutes idle. The idle rule writes the time of every call
into the session, and every write moved the 8-hour end forward again. The manager page asks the server every 30 seconds,
so a page left open stayed signed in for good."""
import datetime
from unittest import mock

from django.test import TestCase, override_settings
from django.utils import timezone

from .test_signin import DEV, PW, make_people


@override_settings(**DEV)
class SessionCapTests(TestCase):
    def setUp(self):
        make_people()
        r = self.client.post("/api/v1/auth/login", {"login_name": "rm1", "password": PW, "client": "web"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 200)
        self.start = timezone.now()

    def me_at(self, **delta):
        with mock.patch("django.utils.timezone.now", return_value=self.start + datetime.timedelta(**delta)):
            return self.client.get("/api/v1/auth/me").status_code

    def test_a_session_in_steady_use_still_ends_8_hours_after_sign_in(self):
        for minutes in range(20, 8 * 60, 20):                       # a call every 20 minutes: never idle
            self.assertEqual(self.me_at(minutes=minutes), 200, minutes)
        self.assertEqual(self.me_at(hours=8, minutes=1), 401)        # 8 hours and 1 minute after sign-in: sign in again
        self.assertEqual(self.me_at(hours=8, minutes=2), 401)

    def test_a_fresh_sign_in_starts_a_new_8_hours(self):
        self.assertEqual(self.me_at(hours=7, minutes=59), 401)       # idle for almost 8 hours: ended by the idle rule
        with mock.patch("django.utils.timezone.now", return_value=self.start + datetime.timedelta(hours=9)):
            r = self.client.post("/api/v1/auth/login", {"login_name": "rm1", "password": PW, "client": "web"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
            self.assertEqual(r.status_code, 200)
        for minutes in range(9 * 60 + 20, 17 * 60, 20):
            self.assertEqual(self.me_at(minutes=minutes), 200, minutes)
        self.assertEqual(self.me_at(hours=17, minutes=1), 401)
