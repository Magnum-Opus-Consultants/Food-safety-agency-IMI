"""Real sign-in, item S2: account management routes with who-may-manage-whom, and the account history written by the database.
Written BEFORE the change (failed on e122548: no routes, no history table).

Louis, 19 Nov 2026: "regional managers/assistant regional managers - inspectors; imi manager - all and ceo - everyone". Nobody manages
his own account. Vets are managed by the IMI manager and the CEO (assumption). Head office reads, manages none.
"""
import json

from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import TestCase, override_settings

from people.models import Abattoir, AccountEvent, Assignment, Device, LoginSession, Person

from .test_signin import DEV, PW

ID_NO = "8001015009087"


def person(login, roles, display=None):
    p = Person.create_with_user(login, display or f"{login} (invented)", password=PW)
    for r, st, sv in roles:
        Assignment.objects.create(person=p, role_id=r, scope_type=st, scope_value=sv)
    return p


class World(TestCase):
    def setUp(self):
        for code, prov in (("INV-A", "PN"), ("INV-B", "PN"), ("INV-C", "PS")):
            Abattoir.objects.create(code=code, name=f"{code} (invented)", species_group="red_meat", province=prov, tier="low")
        self.insp_a = person("insp-a", [("inspector", "abattoir", "INV-A")])
        self.insp_c = person("insp-c", [("inspector", "abattoir", "INV-C")])
        self.insp_two = person("insp-two", [("inspector", "abattoir", "INV-A"), ("inspector", "abattoir", "INV-C")])
        self.vet_a = person("vet-a", [("veterinarian", "abattoir", "INV-A")])
        self.arm_n = person("arm-n", [("arm", "province", "PN")])
        self.rm_n = person("rm-n", [("rm", "province", "PN")])
        self.rm_s = person("rm-s", [("rm", "province", "PS")])
        self.imi = person("imi-1", [("imi_manager", "national", "")])
        self.imi2 = person("imi-2", [("imi_manager", "national", "")])
        self.ho = person("ho-1", [("ho", "national", "")])
        self.ceo = person("ceo-1", [("ceo", "national", "")])
        self.ceo2 = person("ceo-2", [("ceo", "national", "")])

    def as_(self, who):
        self.client.logout()
        self.client.force_login(who.user)

    def post(self, who, url, body):
        self.as_(who)
        return self.client.post("/api/v1/manager/accounts/" + url, body, content_type="application/json")

    def off(self, who, target, reason="Left FSA (test)"):
        return self.post(who, f"{target.pk}/switch-off", {"reason": reason})

    def new(self, who, **kw):
        body = {"login_name": "new-insp", "display_name": "New Inspector (invented)", "role": "inspector", "scope_type": "abattoir",
                "scope_value": "INV-B", "reason": "Joins the pilot (test)", **kw}
        return self.post(who, "new", body)

    def refused(self, r, codes=(403, 404)):
        self.assertIn(r.status_code, codes, r.content[:300])


class WhoMayManageWhomTests(World):
    def test_regional_manager_switches_off_an_inspector_in_his_province(self):
        r = self.off(self.rm_n, self.insp_a)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.insp_a.refresh_from_db()
        self.insp_a.user.refresh_from_db()
        self.assertFalse(self.insp_a.active)
        self.assertFalse(self.insp_a.user.is_active)

    def test_a_regional_manager_of_another_province_is_refused(self):
        self.refused(self.off(self.rm_s, self.insp_a))
        self.insp_a.refresh_from_db()
        self.assertTrue(self.insp_a.active)

    def test_assistant_regional_manager_manages_an_inspector(self):
        r = self.new(self.arm_n)
        self.assertEqual(r.status_code, 201, r.content[:300])
        pid = r.json()["person_id"]
        self.assertEqual(self.post(self.arm_n, f"{pid}/roles", {"role": "inspector", "scope_type": "abattoir", "scope_value": "INV-A",
                                                                 "reason": "Relief at A (test)"}).status_code, 201)
        aid = [a for a in self.client.get(f"/api/v1/manager/accounts/{pid}").json()["assignments"] if a["scope_value"] == "INV-A"][0]["assignment_id"]
        self.assertEqual(self.post(self.arm_n, f"{pid}/roles/{aid}/end", {"reason": "Relief over (test)"}).status_code, 200)
        self.assertEqual(self.post(self.arm_n, f"{pid}/switch-off", {"reason": "Left (test)"}).status_code, 200)
        self.assertEqual(self.post(self.arm_n, f"{pid}/switch-on", {"reason": "Back (test)"}).status_code, 200)

    def test_assistant_regional_manager_cannot_create_outside_his_province_or_another_role(self):
        self.refused(self.new(self.arm_n, scope_value="INV-C"))
        self.refused(self.new(self.arm_n, role="rm", scope_type="province", scope_value="PN"))
        self.refused(self.new(self.arm_n, role="veterinarian", login_name="new-vet", display_name="New Vet (invented)"))
        self.assertFalse(Person.objects.filter(login_name__in=["new-insp", "new-vet"]).exists())

    def test_regional_manager_cannot_manage_a_vet_a_manager_or_a_two_province_inspector(self):
        for t in (self.vet_a, self.arm_n, self.rm_s, self.insp_two, self.imi):
            with self.subTest(target=t.login_name):
                self.refused(self.off(self.rm_n, t))

    def test_an_inspector_is_refused_everything(self):
        self.as_(self.insp_a)
        self.assertEqual(self.client.get("/api/v1/manager/accounts").status_code, 403)
        self.assertEqual(self.client.get(f"/api/v1/manager/accounts/{self.insp_c.pk}").status_code, 403)
        self.refused(self.off(self.insp_a, self.insp_c))
        self.refused(self.new(self.insp_a))
        self.refused(self.post(self.insp_a, f"{self.insp_a.pk}/roles", {"role": "inspector", "scope_type": "abattoir",
                                                                        "scope_value": "INV-B", "reason": "Myself (test)"}))

    def test_imi_manager_manages_everyone_but_a_ceo(self):
        for t in (self.vet_a, self.rm_n, self.ho, self.imi2, self.insp_two):
            with self.subTest(target=t.login_name):
                self.assertEqual(self.off(self.imi, t).status_code, 200)
        self.refused(self.off(self.imi, self.ceo))
        self.assertEqual(self.new(self.imi, login_name="ho-new", display_name="HO New (invented)", role="ho", scope_type="national",
                                  scope_value="").status_code, 201)
        self.refused(self.new(self.imi, login_name="ceo-new", display_name="CEO New (invented)", role="ceo", scope_type="national",
                              scope_value=""))

    def test_ceo_manages_everyone(self):
        for t in (self.imi, self.ceo2, self.vet_a, self.insp_a):
            with self.subTest(target=t.login_name):
                self.assertEqual(self.off(self.ceo, t).status_code, 200)
        self.assertEqual(self.new(self.ceo, login_name="ceo-new", display_name="CEO New (invented)", role="ceo", scope_type="national",
                                  scope_value="").status_code, 201)

    def test_ceo_reads_everything_but_decides_nothing(self):
        from people.scope import permissions_of
        perms = permissions_of(self.ceo)
        self.assertTrue({"record.read", "setup.read", "ledger.read", "alert.read", "accounts.read", "accounts.manage"} <= perms)
        self.assertFalse(perms & {"correction.decide", "alert.ack", "conflict.settle", "nc.review", "nc.withdraw", "nc.correct_24h",
                                  "site.settings.write", "sync.morning", "vet.decide"})

    def test_head_office_reads_but_manages_nobody(self):
        self.as_(self.ho)
        self.assertEqual(self.client.get("/api/v1/manager/accounts").status_code, 200)
        self.refused(self.off(self.ho, self.insp_a))

    def test_nobody_manages_himself(self):
        for who in (self.imi, self.ceo, self.rm_n):
            with self.subTest(who=who.login_name):
                r = self.off(who, who)
                self.assertEqual(r.status_code, 403)
                self.assertEqual(r.json()["code"], "not_yourself")
        r = self.post(self.ceo, f"{self.ceo.pk}/roles", {"role": "imi_manager", "scope_type": "national", "scope_value": "", "reason": "x (test)"})
        self.assertEqual(r.status_code, 403)

    def test_the_list_holds_only_people_in_the_readers_area(self):
        self.as_(self.rm_s)
        names = {p["display_name"] for p in self.client.get("/api/v1/manager/accounts").json()["people"]}
        self.assertIn("insp-c (invented)", names)
        self.assertNotIn("insp-a (invented)", names)
        self.as_(self.imi)
        self.assertEqual(len(self.client.get("/api/v1/manager/accounts").json()["people"]), Person.objects.count())


class AccountRouteRulesTests(World):
    def test_a_reason_is_required(self):
        r = self.off(self.rm_n, self.insp_a, reason="")
        self.assertEqual((r.status_code, r.json()["code"]), (422, "reason_needed"))

    def test_switching_off_twice_is_said_plainly(self):
        self.off(self.rm_n, self.insp_a)
        self.assertEqual(self.off(self.rm_n, self.insp_a).json()["code"], "already_off")

    def test_switching_off_cancels_every_phone_and_pass(self):
        from people.auth import new_phone_session
        new_phone_session(self.insp_a, "p1")
        new_phone_session(self.insp_a, "p2")
        self.off(self.rm_n, self.insp_a)
        self.assertFalse(Device.objects.filter(person=self.insp_a, revoked_at__isnull=True).exists())
        self.assertFalse(LoginSession.objects.filter(person=self.insp_a, revoked_at__isnull=True).exists())

    def test_a_lost_phone_is_cancelled_by_the_manager(self):
        from people.auth import new_phone_session
        dev, tok = new_phone_session(self.insp_a, "lost phone")
        r = self.post(self.rm_n, f"{self.insp_a.pk}/phones/{dev.pk}/cancel", {"reason": "Lost at the plant (test)"})
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.client.logout()
        self.assertEqual(self.client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {tok}", HTTP_X_IMI_PHONE_PAGE="2").status_code, 401)

    def test_a_new_person_has_no_usable_password_and_the_right_kind(self):
        r = self.new(self.rm_n)
        p = Person.objects.get(pk=r.json()["person_id"])
        self.assertFalse(p.user.has_usable_password())
        self.assertTrue(p.is_invented)
        self.assertEqual(r.json()["roles"], ["inspector"])

    def test_a_made_up_database_takes_only_names_marked_invented(self):
        r = self.new(self.rm_n, display_name="Jan Dube")
        self.assertEqual((r.status_code, r.json()["code"]), (422, "display_name_kind"))

    def test_an_id_number_login_is_checked_and_shown_only_by_its_last_four_digits(self):
        r = self.new(self.rm_n, login_name="8001015009088")           # one digit wrong
        self.assertEqual((r.status_code, r.json()["code"]), (422, "login_name_invalid"))
        r = self.new(self.rm_n, login_name=ID_NO)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["login_hint"], "...9087")
        self.assertNotIn(ID_NO, json.dumps(r.json()))
        self.assertNotIn(ID_NO, json.dumps(self.client.get("/api/v1/manager/accounts").json()))
        self.assertNotIn(ID_NO, json.dumps(list(AccountEvent.objects.values("detail", "reason", "actor_note"))))

    def test_a_login_name_in_use_is_refused_whatever_the_capitals(self):
        r = self.new(self.rm_n, login_name="INSP-A")
        self.assertEqual((r.status_code, r.json()["code"]), (409, "login_name_taken"))

    def test_an_inspector_is_given_at_an_abattoir_only(self):
        r = self.new(self.rm_n, scope_type="province", scope_value="PN")
        self.assertEqual((r.status_code, r.json()["code"]), (422, "scope_not_allowed"))

    def test_options_list_only_what_the_caller_may_give(self):
        self.as_(self.rm_n)
        opts = self.client.get("/api/v1/manager/accounts/options").json()["may_give"]
        self.assertEqual(opts, [{"role": "inspector", "scope_type": "abattoir", "choices": ["INV-A", "INV-B"]}])

    @override_settings(**DEV)
    def test_scope_is_unchanged_by_switching_off_and_on(self):
        before = self._setup_codes("insp-a")
        self.off(self.rm_n, self.insp_a)
        self.post(self.rm_n, f"{self.insp_a.pk}/switch-on", {"reason": "Back (test)"})
        self.assertEqual(self._setup_codes("insp-a"), before)

    def _setup_codes(self, login):
        self.client.logout()
        tok = self.client.post("/api/v1/auth/login", {"login_name": login, "password": PW, "client": "phone"},
                               content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2").json()["token"]
        body = self.client.get("/api/v1/setup", HTTP_AUTHORIZATION=f"Bearer {tok}", HTTP_X_IMI_PHONE_PAGE="2").json()
        return [a["code"] for a in body["abattoirs"]], body["person"]["permissions"]


class AccountHistoryTests(World):
    def lines(self, subject):
        return list(AccountEvent.objects.filter(subject_id=subject.pk).order_by("event_no"))

    def test_every_account_change_writes_its_line_with_actor_and_reason(self):
        start = AccountEvent.objects.count()
        self.off(self.rm_n, self.insp_a, reason="Left FSA (test)")
        ln = [e for e in self.lines(self.insp_a) if e.event_no > start]
        self.assertEqual([e.kind for e in ln if e.kind == "switched_off"], ["switched_off"])
        off = [e for e in ln if e.kind == "switched_off"][0]
        self.assertEqual((off.actor_id, off.reason), (self.rm_n.pk, "Left FSA (test)"))
        self.assertNotIn("login_switched_off_alone", [e.kind for e in ln])            # both switches together: one line
        r = self.new(self.rm_n)
        p = Person.objects.get(pk=r.json()["person_id"])
        kinds = [e.kind for e in self.lines(p)]
        self.assertEqual(kinds[:2], ["created", "role_given"])
        self.assertTrue(all(e.actor_id == self.rm_n.pk for e in self.lines(p)))

    def test_no_password_or_hash_in_any_line(self):
        self.insp_a.user.set_password("koei kalwe in die kraal")
        self.insp_a.user.save()
        kinds = [e.kind for e in self.lines(self.insp_a)]
        self.assertIn("password_changed", kinds)
        text = json.dumps(list(AccountEvent.objects.values("detail", "reason", "actor_note", "kind")))
        self.assertNotIn("pbkdf2", text)
        self.assertNotIn("kraal", text)

    def test_a_change_made_outside_the_program_is_still_recorded(self):
        with connection.cursor() as cur:
            cur.execute("UPDATE people_person SET active = false WHERE person_id = %s", [self.insp_c.pk])
        last = self.lines(self.insp_c)[-1]
        self.assertEqual(last.kind, "switched_off")
        self.assertIsNone(last.actor_id)
        self.assertEqual(last.actor_note, "no actor given: changed outside the program")

    def test_the_history_cannot_be_changed_or_deleted(self):
        for sql in ("UPDATE people_accountevent SET reason = 'x'", "DELETE FROM people_accountevent", "TRUNCATE people_accountevent"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                with transaction.atomic(), connection.cursor() as cur:
                    cur.execute(sql)

    def test_people_assignments_and_phones_are_never_deleted(self):
        from people.auth import new_phone_session
        new_phone_session(self.insp_a, "p")
        for sql in ("DELETE FROM people_assignment", "DELETE FROM people_device", "DELETE FROM people_person WHERE login_name = 'ceo-2'"):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                with transaction.atomic(), connection.cursor() as cur:
                    cur.execute(sql)

    def test_the_chain_checks_and_a_hand_altered_line_is_found(self):
        from people.history import verify_account_chain
        self.off(self.rm_n, self.insp_a)
        self.assertEqual(verify_account_chain(), [])
        with connection.cursor() as cur:                      # in this test's own transaction only (rolled back at the end)
            cur.execute("ALTER TABLE people_accountevent DISABLE TRIGGER no_change")
            cur.execute("UPDATE people_accountevent SET reason = 'changed by hand' WHERE event_no = 3")
            cur.execute("ALTER TABLE people_accountevent ENABLE TRIGGER no_change")
        self.assertEqual(verify_account_chain(), [(3, "content changed")])

    def test_a_missing_line_is_found(self):
        from people.history import verify_account_chain
        with connection.cursor() as cur:
            cur.execute("ALTER TABLE people_accountevent DISABLE TRIGGER no_change")
            cur.execute("DELETE FROM people_accountevent WHERE event_no = 2")
            cur.execute("ALTER TABLE people_accountevent ENABLE TRIGGER no_change")
        self.assertEqual(verify_account_chain(), [(2, "line missing")])

    def test_a_role_ended_is_recorded_and_the_role_kept(self):
        a = Assignment.objects.get(person=self.insp_a)
        self.post(self.rm_n, f"{self.insp_a.pk}/roles/{a.pk}/end", {"reason": "Moved (test)"})
        a.refresh_from_db()
        self.assertIsNotNone(a.valid_to)
        self.assertEqual(self.lines(self.insp_a)[-1].kind, "role_ended")
