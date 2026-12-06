"""Review decision D6 (13 Nov 2026), decided on technical grounds, written before the change.

The manager page asks the server for its lists every 30 seconds on its own. That counted as activity, so an open page was
never "idle" (the 30-minute idle rule of design section 6 could never fire while the page was open). Now the page marks
those timer calls (header X-IMI-Auto-Refresh: 1, GET only) and the server leaves the idle clock alone for them. A real
click (a call without the mark) still counts. The 8-hour end from the sign-in is unchanged (F-S7)."""
import datetime
from unittest import mock

from django.test import TestCase, override_settings
from django.utils import timezone

from .test_signin import DEV, PW, make_people

AUTO = {"HTTP_X_IMI_AUTO_REFRESH": "1"}


@override_settings(**DEV)
class AutoRefreshIdleTests(TestCase):
    def setUp(self):
        make_people()
        r = self.client.post("/api/v1/auth/login", {"login_name": "rm1", "password": PW, "client": "web"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 200)
        self.start = timezone.now()

    def at(self, url="/api/v1/manager/today", **delta):
        return self.at_with(url, {}, **delta)

    def at_with(self, url, extra, **delta):
        with mock.patch("django.utils.timezone.now", return_value=self.start + datetime.timedelta(**delta)):
            return self.client.get(url, **extra).status_code

    def test_calls_the_page_marks_as_its_own_timer_do_not_keep_a_session_awake(self):
        for minutes in (10, 20, 29):                                  # the page's timer, all inside the 30 minutes: served
            self.assertEqual(self.at_with("/api/v1/manager/today", AUTO, minutes=minutes), 200, minutes)
        # 31 minutes after the sign-in, nobody has clicked since the sign-in: the idle rule has ended it
        self.assertEqual(self.at_with("/api/v1/manager/today", AUTO, minutes=31), 401)

    def test_a_real_call_still_counts_as_activity(self):
        self.assertEqual(self.at(minutes=25), 200)                    # a real click at 25 minutes
        self.assertEqual(self.at_with("/api/v1/manager/today", AUTO, minutes=50), 200)     # 25 minutes after the click
        self.assertEqual(self.at_with("/api/v1/manager/today", AUTO, minutes=56), 401)     # 31 minutes after the click

    def test_an_auto_call_does_not_extend_what_a_real_click_gave(self):
        self.assertEqual(self.at(minutes=25), 200)
        self.assertEqual(self.at_with("/api/v1/manager/today", AUTO, minutes=45), 200)
        self.assertEqual(self.at_with("/api/v1/manager/today", AUTO, minutes=54), 200)     # 29 minutes after the click
        self.assertEqual(self.at(minutes=56), 401)                    # 31 minutes after the click: ended (a real call too)

    def test_a_page_left_open_for_hours_with_only_timer_calls_ends_at_30_minutes_idle(self):
        results = [self.at_with("/api/v1/manager/today", AUTO, minutes=m) for m in range(1, 90)]
        self.assertEqual(results[:29], [200] * 29)
        self.assertEqual(set(results[30:]), {401})

    def test_the_mark_is_honoured_for_reads_only(self):
        # a write that carries the mark still counts as activity (the mark is for the page's own timer, which only reads)
        with mock.patch("django.utils.timezone.now", return_value=self.start + datetime.timedelta(minutes=25)):
            self.client.post("/api/v1/manager/alerts/00000000-0000-0000-0000-000000000000/ack", {}, content_type="application/json",
                             **AUTO)
        self.assertEqual(self.at_with("/api/v1/manager/today", AUTO, minutes=50), 200)

    def test_the_8_hour_end_is_unchanged(self):
        for minutes in range(20, 8 * 60, 20):
            self.assertEqual(self.at(minutes=minutes), 200, minutes)
        self.assertEqual(self.at(hours=8, minutes=1), 401)
