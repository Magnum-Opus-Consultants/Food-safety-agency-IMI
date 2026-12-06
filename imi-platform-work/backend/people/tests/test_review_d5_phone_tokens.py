"""Review decision D5 (13 Nov 2026), decided on technical grounds, written before the change.

Design section 6: the phone has a bearer token (30 days), the manager page has a cookie session (8 hours, 30 minutes idle).
Before D5 a regional manager could sign in as "phone" and get a 30-day token that worked on the manager routes, with no
8-hour end and no page token. Now: a phone token is given only to a person who holds the inspector's permission
(sync.morning), and a phone token is refused on every /manager/... route. A manager's web session on the phone-only
route (sync) stays refused (a manager does not hold sync.morning); that is unchanged and is pinned here."""
from django.test import TestCase, override_settings

from people.auth import new_phone_session
from people.models import Assignment, Device, LoginSession, Person

from .test_signin import DEV, PW, make_people


@override_settings(**DEV)
class PhoneTokenTests(TestCase):
    def setUp(self):
        self.ab, self.insp, self.rm = make_people()

    def login(self, name, client="phone"):
        return self.client.post("/api/v1/auth/login", {"login_name": name, "password": PW, "client": client}, content_type="application/json", HTTP_X_IMI_PHONE_PAGE="2")

    def test_a_manager_cannot_sign_in_as_a_phone(self):
        before = (Device.objects.count(), LoginSession.objects.count())
        r = self.login("rm1")
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("token", r.json())
        self.assertEqual((Device.objects.count(), LoginSession.objects.count()), before)      # no device and no session made

    def test_the_same_manager_signs_in_on_the_web_as_before(self):
        self.assertEqual(self.login("rm1", client="web").status_code, 200)

    def test_an_inspector_still_gets_a_phone_token(self):
        self.assertEqual(self.login("insp1").status_code, 200)

    def test_a_person_with_no_role_gets_no_phone_token(self):
        Person.create_with_user("norole", "No role (invented)", password=PW)
        self.assertEqual(self.login("norole").status_code, 403)

    def test_a_phone_token_is_refused_on_the_manager_routes(self):
        # one person who is an inspector AND a regional manager ("or me, the regional manager"): the phone sign-in is allowed
        both = Person.create_with_user("both1", "Both (invented)", password=PW)
        Assignment.objects.create(person=both, role_id="inspector", scope_type="abattoir", scope_value="INV-A")
        Assignment.objects.create(person=both, role_id="rm", scope_type="province", scope_value="PN")
        tok = self.login("both1").json()["token"]
        auth = {"HTTP_AUTHORIZATION": f"Bearer {tok}", "HTTP_X_IMI_PHONE_PAGE": "2"}
        for url in ("/api/v1/manager/today", "/api/v1/manager/alerts", "/api/v1/manager/conflicts", "/api/v1/manager/corrections"):
            self.assertEqual(self.client.get(url, **auth).status_code, 403, url)
        for url in ("/api/v1/manager/alerts/x/ack", "/api/v1/manager/conflicts/x/settle", "/api/v1/manager/corrections/x/approve"):
            self.assertEqual(self.client.post(url, {}, content_type="application/json", **auth).status_code, 403, url)
        # the phone's own routes still work with that token
        self.assertEqual(self.client.get("/api/v1/auth/me", **auth).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/setup", **auth).status_code, 200)
        # and the same person on the manager page (cookie session) is served
        self.client.logout()
        self.assertEqual(self.login("both1", client="web").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/manager/today").status_code, 200)

    def test_a_manager_phone_token_made_before_this_rule_is_refused_everywhere(self):
        dev, tok = new_phone_session(self.rm, "old phone")          # what the old sign-in handed out
        auth = {"HTTP_AUTHORIZATION": f"Bearer {tok}", "HTTP_X_IMI_PHONE_PAGE": "2"}
        self.assertEqual(self.client.get("/api/v1/manager/today", **auth).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/auth/me", **auth).status_code, 401)

    def test_a_manager_web_session_on_the_phone_only_route_stays_refused(self):
        self.assertEqual(self.login("rm1", client="web").status_code, 200)
        r = self.client.post("/api/v1/sync", {"device_id": "x", "device_time": "x", "messages": []}, content_type="application/json")
        self.assertIn(r.status_code, (401, 403))
