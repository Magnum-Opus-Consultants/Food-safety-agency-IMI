"""Real sign-in, item S3: the one-time set-up code, end to end (design 2.5; Louis 19 Nov 2026). Written BEFORE the change.

Issued by a manager (8 characters, shown once, stored only as a hash), used once by the person to choose his OWN password, dead after
24 hours, cancelled by a newer code; using it cancels every phone and session he had. Wrong codes count as wrong sign-in tries.
"""
import datetime
import json
import logging
import re
from unittest import mock

from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import override_settings
from django.utils import timezone

from people.models import AccountEvent, Device, LoginSession, Person, SetupCode

from .test_s2_account_management import ID_NO, World, person
from .test_signin import DEV, PW

GOOD = "koei kalwe in die kraal"          # 23 characters: fine for an inspector and for a manager
CODE_RE = re.compile(r"^[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{4}-[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{4}$")


@override_settings(**DEV)
class SetupCodeTests(World):
    def give(self, who, target, reason="First sign-in (test)"):
        return self.post(who, f"{target.pk}/setup-code", {"reason": reason})

    def use(self, login, code, pw=GOOD, client="phone", **extra):
        self.client.logout()
        return self.client.post("/api/v1/auth/setup-code", {"login_name": login, "code": code, "new_password": pw, "client": client},
                                content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2", **extra)

    def test_a_code_is_shown_once_in_the_agreed_form_and_stored_only_as_a_hash(self):
        r = self.give(self.rm_n, self.insp_a)
        self.assertEqual(r.status_code, 201, r.content[:300])
        code = r.json()["code"]
        self.assertRegex(code, CODE_RE)
        row = SetupCode.objects.get(person=self.insp_a)
        self.assertTrue(row.code_hash.startswith("pbkdf2_sha256$"))
        raw = code.replace("-", "")
        self.assertNotIn(raw, json.dumps(list(SetupCode.objects.values()), default=str))
        self.assertNotIn(raw, json.dumps(list(AccountEvent.objects.values("detail", "reason", "actor_note")), default=str))
        detail = self.client.get(f"/api/v1/manager/accounts/{self.insp_a.pk}").json()
        self.assertTrue(detail["setup_code"]["live"])
        self.assertNotIn(raw, json.dumps(detail))
        self.assertEqual(row.expires_at - row.issued_at, datetime.timedelta(hours=24))

    def test_the_person_chooses_his_own_password_and_every_old_phone_and_session_ends(self):
        from people.auth import new_phone_session
        old_dev, old_tok = new_phone_session(self.insp_a, "old phone")
        code = self.give(self.rm_n, self.insp_a).json()["code"]
        r = self.use("insp-a", code.lower().replace("-", " "))           # typed in small letters with a space: still right
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertTrue(r.json()["token"])
        self.insp_a.user.refresh_from_db()
        self.assertTrue(self.insp_a.user.check_password(GOOD))
        self.assertEqual(self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {old_tok}", HTTP_X_IMI_PHONE_PAGE="2").status_code, 401)
        old_dev.refresh_from_db()
        self.assertIsNotNone(old_dev.revoked_at)
        self.assertEqual(self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {r.json()['token']}", HTTP_X_IMI_PHONE_PAGE="2").status_code, 200)
        kinds = [e.kind for e in AccountEvent.objects.filter(subject_id=self.insp_a.pk).order_by("event_no")]
        for k in ("setup_code_given", "setup_code_used", "password_changed", "device_cancelled"):
            self.assertIn(k, kinds)

    def test_an_office_session_ends_when_the_code_is_used(self):
        self.client.post("/api/v1/auth/login", {"login_name": "rm-n", "password": PW, "client": "web"}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        web = self.client.cookies["sessionid"].value
        code = self.give(self.imi, self.rm_n).json()["code"]
        self.assertEqual(self.use("rm-n", code, client="web").status_code, 200)
        self.client.logout()
        self.client.cookies["sessionid"] = web
        self.assertEqual(self.client.get("/api/v1/manager/today").status_code, 401)

    def test_a_manager_signs_in_on_the_office_page_with_the_code(self):
        code = self.give(self.imi, self.rm_n).json()["code"]
        r = self.use("rm-n", code, client="web")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/me").json()["login_hint"], "rm-n")

    def test_a_code_works_once(self):
        code = self.give(self.rm_n, self.insp_a).json()["code"]
        self.assertEqual(self.use("insp-a", code).status_code, 200)
        self.assertEqual(self.use("insp-a", code, pw="another long sentence here").status_code, 401)

    def test_a_code_dies_after_24_hours(self):
        code = self.give(self.rm_n, self.insp_a).json()["code"]
        later = timezone.now() + datetime.timedelta(hours=24, minutes=1)
        with mock.patch("django.utils.timezone.now", return_value=later):
            self.assertEqual(self.use("insp-a", code).status_code, 401)

    def test_a_code_still_works_just_before_24_hours(self):
        code = self.give(self.rm_n, self.insp_a).json()["code"]
        later = timezone.now() + datetime.timedelta(hours=23, minutes=59)
        with mock.patch("django.utils.timezone.now", return_value=later):
            self.assertEqual(self.use("insp-a", code).status_code, 200)

    def test_a_second_code_cancels_the_first(self):
        first = self.give(self.rm_n, self.insp_a).json()["code"]
        second = self.give(self.arm_n, self.insp_a).json()["code"]
        self.assertEqual(self.use("insp-a", first).status_code, 401)
        self.assertEqual(self.use("insp-a", second).status_code, 200)
        self.assertEqual(SetupCode.objects.filter(person=self.insp_a, cancelled_at__isnull=False).count(), 1)

    def test_no_code_for_a_switched_off_person(self):
        code = self.give(self.rm_n, self.insp_a).json()["code"]
        self.off(self.rm_n, self.insp_a)
        self.assertEqual(self.use("insp-a", code).status_code, 401)
        r = self.give(self.rm_n, self.insp_a)
        self.assertEqual((r.status_code, r.json()["code"]), (409, "switched_off"))

    def test_nobody_gives_himself_a_code_and_only_in_his_own_area(self):
        r = self.give(self.rm_n, self.rm_n)
        self.assertEqual((r.status_code, r.json()["code"]), (403, "not_yourself"))
        self.assertIn(self.give(self.rm_s, self.insp_a).status_code, (403, 404))
        self.assertIn(self.give(self.rm_n, self.vet_a).status_code, (403, 404))
        self.assertIn(self.give(self.insp_c, self.insp_a).status_code, (403, 404))
        self.assertFalse(SetupCode.objects.exists())

    def test_wrong_codes_count_as_wrong_tries(self):
        code = self.give(self.rm_n, self.insp_a).json()["code"]
        for _ in range(5):
            self.assertEqual(self.use("insp-a", "AAAA-AAAA").status_code, 401)
        self.assertEqual(self.use("insp-a", code).status_code, 429)

    def test_a_weak_password_keeps_the_code_and_is_not_a_wrong_try(self):
        code = self.give(self.rm_n, self.insp_a).json()["code"]
        for weak in ("short", "12345678901", "insp-a-and-more", code, "password123"):
            r = self.use("insp-a", code, pw=weak)
            self.assertEqual((r.status_code, r.json()["code"]), (422, "password_rules"), weak)
        self.assertEqual(self.use("insp-a", code).status_code, 200)

    def test_a_manager_needs_twelve_characters(self):
        code = self.give(self.imi, self.rm_n).json()["code"]
        self.assertEqual(self.use("rm-n", code, pw="koei kalwe!", client="web").status_code, 422)
        self.assertEqual(self.use("rm-n", code, client="web").status_code, 200)

    def test_an_id_number_login_uses_a_code_and_never_the_id_as_password(self):
        p = person(ID_NO, [("inspector", "abattoir", "INV-A")], display="Thandi Nkosi (invented)")
        code = self.give(self.rm_n, p).json()["code"]
        self.assertEqual(self.use(ID_NO, code, pw=ID_NO + "x").status_code, 422)
        with self.assertLogs("imi.auth", level="INFO") as logs:
            self.assertEqual(self.use(ID_NO, code).status_code, 200)
        self.assertNotIn(ID_NO, "\n".join(logs.output))

    def test_no_code_or_password_in_a_log_line(self):
        code = self.give(self.rm_n, self.insp_a).json()["code"]
        with self.assertLogs(level="INFO") as logs:
            logging.getLogger("imi.auth").info("marker")
            self.use("insp-a", "AAAA-AAAA")
            self.use("insp-a", code)
        text = "\n".join(logs.output)
        self.assertNotIn(code, text)
        self.assertNotIn(code.replace("-", ""), text)
        self.assertNotIn(GOOD, text)

    def test_the_route_is_an_open_door_with_an_agreed_shape(self):
        self.client.logout()
        r = self.client.post("/api/v1/auth/setup-code", {"login_name": "insp-a", "code": "x", "new_password": "y", "client": "x"},
                             content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 422)
        r = self.client.post("/api/v1/auth/setup-code", {"login_name": "insp-a", "code": "x", "new_password": "y", "client": "phone",
                                                          "admin": True}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")
        self.assertEqual(r.status_code, 422)

    @override_settings(IMI_ENV="")
    def test_no_door_no_code(self):
        self.assertEqual(self.use("insp-a", "AAAA-AAAA").status_code, 503)


class SetupCodeDatabaseTests(World):
    def setUp(self):
        super().setUp()
        from people.setupcodes import issue_code
        self.shown, self.row = issue_code(self.insp_a, issued_by=self.rm_n, reason="test")

    def sql(self, q, params=()):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute(q, params)

    def test_a_code_row_is_never_deleted_or_rewritten(self):
        for q in ("DELETE FROM people_setupcode", "TRUNCATE people_setupcode CASCADE",
                  "UPDATE people_setupcode SET code_hash = 'x'", "UPDATE people_setupcode SET expires_at = now() + interval '9 days'"):
            with self.subTest(q=q), self.assertRaises(DatabaseError):
                self.sql(q)

    def test_used_once_only(self):
        self.sql("UPDATE people_setupcode SET used_at = now()")
        with self.assertRaises(DatabaseError):
            self.sql("UPDATE people_setupcode SET used_at = now() + interval '1 hour'")
        with self.assertRaises(DatabaseError):
            self.sql("UPDATE people_setupcode SET cancelled_at = now()")

    def test_nobody_gives_himself_a_code_even_in_sql(self):
        with self.assertRaises(IntegrityError):
            self.sql("INSERT INTO people_setupcode (code_id, person_id, code_hash, issued_by_id, issued_at, expires_at) "
                     "VALUES (gen_random_uuid(), %s, 'x', %s, now(), now() + interval '1 day')", [self.rm_n.pk, self.rm_n.pk])

    def test_one_live_code_per_person(self):
        with self.assertRaises(IntegrityError):
            self.sql("INSERT INTO people_setupcode (code_id, person_id, code_hash, issued_at, expires_at) "
                     "VALUES (gen_random_uuid(), %s, 'x', now(), now() + interval '1 day')", [self.insp_a.pk])

    def test_device_and_session_rows_are_kept_when_cancelled(self):
        from people.accounts import cancel_phones_and_sessions
        from people.auth import new_phone_session
        new_phone_session(self.insp_a, "p")
        cancel_phones_and_sessions(self.insp_a)
        self.assertEqual(Device.objects.filter(person=self.insp_a).count(), 1)
        self.assertEqual(LoginSession.objects.filter(person=self.insp_a).count(), 1)
        self.assertTrue(Person.objects.filter(pk=self.insp_a.pk).exists())
