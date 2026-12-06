"""Item 15: the permission and scope sweep. EVERY API route, called by EVERY kind of caller.

For each route the expected answer follows from two facts only: does the caller's role carry the route's permission
(the role table), and is the object in the caller's scope. A route the sweep does not know (no URL recipe below) FAILS
the sweep, so a new route cannot be added without its refused calls being tested.
"""
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase

from core.access import OPEN_ROUTES, api_routes
from ledger.models import ConflictCase, CorrectionRequest
from ledger.tests.helpers import entry_msg, make_world, results, sync
from ledger.tests.test_decisions import MorningCase
from people.scope import permissions_of

import base64
SIG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 200).decode()


class PermissionSweep(MorningCase):
    def setUp(self):
        super().setUp()
        from alerts.models import Alert
        seen = self.state()["last_chain_seq"]
        self.put("pre.floor", 1, {"answer": "no"})
        held = results(sync(self, self.insp2, self.dev2, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"}, base=seen)]))[0]
        self.case_id = held["case_id"]
        self.decide("not", "Sweep (test)")
        self.alert_id = str(Alert.objects.filter(alert_type="may_not_commence").first().alert_id)
        self.resolve("Fixed (test)")
        self.decide("may", "Fixed (test)")
        self.nc_id = self.send("nc.raise", {"area": "Lairage", "category": "c", "level": "Minor", "description": "Sweep (test)"})[0]["nc_id"]
        st = self.state()
        self.send("morning.close", {"signature_png": SIG, "facts_hash": st["facts_hash"]})
        self.request_id = self.send("correction.request", {"item_key": "pre.ster", "slot": 2, "proposed": {"number": "2", "value": "84"},
                                                          "reason": "Sweep (test)"})[0]["request_id"]
        from people.models import Person, Assignment
        self.ho = Person.create_with_user("ho1", "ho1 (invented)", password=None)
        Assignment.objects.create(person=self.ho, role_id="ho", scope_type="national", scope_value="")
        self.care = Person.create_with_user("care1", "care1 (invented)", password=None)
        Assignment.objects.create(person=self.care, role_id="caretaker", scope_type="national", scope_value="")
        self.bare = get_user_model().objects.create_user("bare-user")
        # Addendum 08 4.2 (R27): a vet in scope (INV-A) and a vet out of scope (INV-C) call every route as well
        self.vet_in = Person.create_with_user("vet-in", "vet-in (invented)", password=None)
        Assignment.objects.create(person=self.vet_in, role_id="veterinarian", scope_type="abattoir", scope_value="INV-A")
        self.vet_out = Person.create_with_user("vet-out", "vet-out (invented)", password=None)
        Assignment.objects.create(person=self.vet_out, role_id="veterinarian", scope_type="abattoir", scope_value="INV-C")
        # real sign-in S2: the CEO (reads everything, manages every account, decides nothing)
        self.ceo = Person.create_with_user("ceo1", "ceo1 (invented)", password=None)
        Assignment.objects.create(person=self.ceo, role_id="ceo", scope_type="national", scope_value="")

    # how to call each route: (url, method, body). Object routes use the record, alert, case and request made above.
    def recipes(self):
        r, a, c, q = self.rid, self.alert_id, self.case_id, self.request_id
        return {
            "api/healthz": [("/api/healthz", "get", None)],
            "api/readyz": [("/api/readyz", "get", None)],
            "api/v1/auth/login": [("/api/v1/auth/login", "post", {"login_name": "x", "password": "y", "client": "phone"})],
            "api/v1/auth/logout": [("/api/v1/auth/logout", "post", {})],
            "api/v1/auth/me": [("/api/v1/auth/me", "get", None)],
            "api/v1/auth/csrf": [("/api/v1/auth/csrf", "get", None)],
            "api/v1/setup": [("/api/v1/setup", "get", None)],
            "api/v1/forms/<str:form_code>/versions/<int:version_no>": [("/api/v1/forms/RM-MORNING/versions/1", "get", None)],
            "api/v1/forms/<str:form_code>/current": [("/api/v1/forms/RM-MORNING/current", "get", None)],
            "api/v1/sync": [("/api/v1/sync", "post", None)],
            "api/v1/open-days": [("/api/v1/open-days", "get", None)],
            # Production (spec 29 Nov 2026): the Production definition as data (form.read, like the forms; no object, no scope)
            "api/v1/production/definition": [("/api/v1/production/definition?species_group=red_meat", "get", None)],
            "api/v1/records/<str:record_id>/state": [(f"/api/v1/records/{r}/state", "get", None)],
            "api/v1/records/<str:record_id>/morning-report": [(f"/api/v1/records/{r}/morning-report", "get", None)],
            "api/v1/records/<str:record_id>/ledger": [(f"/api/v1/records/{r}/ledger", "get", None)],
            "api/v1/manager/today": [("/api/v1/manager/today", "get", None)],
            "api/v1/manager/alerts": [("/api/v1/manager/alerts", "get", None)],
            "api/v1/manager/alerts/<str:alert_id>/ack": [(f"/api/v1/manager/alerts/{a}/ack", "post", {})],
            "api/v1/manager/conflicts": [("/api/v1/manager/conflicts", "get", None)],
            "api/v1/manager/conflicts/<str:case_id>/settle": [(f"/api/v1/manager/conflicts/{c}/settle", "post", {"outcome": "bad-on-purpose"})],
            "api/v1/manager/corrections": [("/api/v1/manager/corrections", "get", None)],
            "api/v1/manager/corrections/<str:request_id>/approve": [(f"/api/v1/manager/corrections/{q}/approve", "post", {"bad": 1})],
            "api/v1/manager/corrections/<str:request_id>/reject": [(f"/api/v1/manager/corrections/{q}/reject", "post", {"bad": 1})],
            "api/v1/me/notifications": [("/api/v1/me/notifications", "get", None)],
            # form v2 (addendum 08 3.2, R20): the site reading numbers (read: record.read; write: site.settings.write = rm and ho only)
            "api/v1/manager/site-settings": [("/api/v1/manager/site-settings", "get", None)],
            "api/v1/manager/site-settings/set": [("/api/v1/manager/site-settings/set", "post", {"abattoir_id": str(self.ab_a.abattoir_id),
                                                                                                "item_key": "bad-on-purpose", "required_readings": 3, "reason": "Sweep (test)"})],
            # vet slice 2 (addendum 08 4.3, 4.4; R29): vet.decide / vet.confirm, own abattoirs only
            "api/v1/vet/detentions": [("/api/v1/vet/detentions", "get", None)],
            "api/v1/vet/records/<str:record_id>/decide": [(f"/api/v1/vet/records/{r}/decide", "post", {"bad": 1})],
            "api/v1/vet/records/<str:record_id>/confirm": [(f"/api/v1/vet/records/{r}/confirm", "post", {"bad": 1})],
            # batch A part 1 (addendum 11 2.7): the CAR print (record.read or record.read.own, in scope) and the register (record.read)
            "api/v1/records/<str:record_id>/cars/<str:nc_id>/print": [(f"/api/v1/records/{r}/cars/{self.nc_id}/print", "get", None),
                                                                      (f"/api/v1/records/{r}/cars/{self.nc_id}/print?for=external", "get", None)],
            "api/v1/cars/register": [("/api/v1/cars/register", "get", None)],
            # A6: bodies that are refused on purpose (422), so the sweep changes nothing
            "api/v1/records/<str:record_id>/cars/<str:nc_id>/withdraw": [(f"/api/v1/records/{r}/cars/{self.nc_id}/withdraw", "post", {"kind": "bad"})],
            "api/v1/records/<str:record_id>/cars/<str:nc_id>/due-change": [(f"/api/v1/records/{r}/cars/{self.nc_id}/due-change", "post", {"bad": 1})],
            "api/v1/records/<str:record_id>/cars/<str:nc_id>/review": [(f"/api/v1/records/{r}/cars/{self.nc_id}/review", "post", {"outcome": "bad"})],
            # batch A part 2, A9: the regional manager's 24-hour correction (only 'nc.correct_24h', the RM in scope)
            "api/v1/records/<str:record_id>/cars/<str:nc_id>/correct": [(f"/api/v1/records/{r}/cars/{self.nc_id}/correct", "post", {"level": "bad"})],
            # A3b: the C015 print (record.read or record.read.own, in scope; 409 here: the sweep's day has no notifiable disease)
            "api/v1/records/<str:record_id>/c015": [(f"/api/v1/records/{r}/c015", "get", None)],
            # A14: the vet's check on site (vet.nc_check, own abattoirs, signed in); a body refused on purpose (422)
            "api/v1/vet/cars": [("/api/v1/vet/cars", "get", None)],
            "api/v1/vet/records/<str:record_id>/cars/<str:nc_id>/check": [(f"/api/v1/vet/records/{r}/cars/{self.nc_id}/check", "post", {"bad": 1})],
            # batch A part 2, PICKLIST: the FSA people of abattoir A, for the phone's Raise screen (sync.morning, own abattoir only)
            "api/v1/phone/fsa-people": [(f"/api/v1/phone/fsa-people?abattoir_id={self.ab_a.abattoir_id}", "get", None)],
            # real sign-in S1: the warning line after many wrong sign-in tries (accounts.read)
            "api/v1/manager/accounts/warnings": [("/api/v1/manager/accounts/warnings", "get", None)],
            # real sign-in S2: account management (accounts.read / accounts.manage); write bodies refused on purpose (422)
            "api/v1/manager/accounts": [("/api/v1/manager/accounts", "get", None)],
            "api/v1/manager/accounts/options": [("/api/v1/manager/accounts/options", "get", None)],
            "api/v1/manager/accounts/new": [("/api/v1/manager/accounts/new", "post", {"bad": 1})],
            "api/v1/manager/accounts/<str:person_id>": [(f"/api/v1/manager/accounts/{self.insp1.pk}", "get", None)],
            "api/v1/manager/accounts/<str:person_id>/switch-off": [(f"/api/v1/manager/accounts/{self.insp1.pk}/switch-off", "post", {"bad": 1})],
            "api/v1/auth/setup-code": [("/api/v1/auth/setup-code", "post", {"bad": 1})],
            "api/v1/manager/accounts/<str:person_id>/setup-code": [(f"/api/v1/manager/accounts/{self.insp1.pk}/setup-code", "post", {"bad": 1})],
            "api/v1/manager/accounts/<str:person_id>/switch-on": [(f"/api/v1/manager/accounts/{self.insp1.pk}/switch-on", "post", {"bad": 1})],
            "api/v1/manager/accounts/<str:person_id>/phones/<str:device_id>/cancel": [
                (f"/api/v1/manager/accounts/{self.insp1.pk}/phones/{self.dev1.pk}/cancel", "post", {"bad": 1})],
            "api/v1/manager/accounts/<str:person_id>/roles": [(f"/api/v1/manager/accounts/{self.insp1.pk}/roles", "post", {"bad": 1})],
            "api/v1/manager/accounts/<str:person_id>/roles/<str:assignment_id>/end": [
                (f"/api/v1/manager/accounts/{self.insp1.pk}/roles/1/end", "post", {"bad": 1})],
            # reporting (28 Nov 2026): 'report.read', the caller's own scope; a province outside it is refused (reports.tests)
            "api/v1/manager/reports/options": [("/api/v1/manager/reports/options", "get", None)],
            "api/v1/manager/reports/run": [("/api/v1/manager/reports/run?finding=AM&measure=inspected&period=week", "get", None)],
            "api/v1/manager/reports/export": [("/api/v1/manager/reports/export?fmt=xlsx&finding=NC&period=day", "get", None)],
            "api/v1/manager/reports/jobs/<str:job_id>": [(f"/api/v1/manager/reports/jobs/{uuid.uuid4()}", "get", None)],
            "api/v1/manager/reports/jobs/<str:job_id>/file": [(f"/api/v1/manager/reports/jobs/{uuid.uuid4()}/file", "get", None)],
        }

    def callers(self):
        return {"signed out": None, "bare user (no person)": self.bare, "inspector A": self.insp1, "inspector C (other abattoir)": self.insp3,
                "assistant RM North": self.arm, "RM North": self.rm, "RM South": self.rm_s, "IMI manager": self.imi, "head office": self.ho,
                "caretaker": self.care, "PEO": self.peo, "vet in scope": self.vet_in, "vet out of scope": self.vet_out, "CEO": self.ceo}

    def in_scope(self, who, perms):
        """Is record A (abattoir INV-A, province PN) in this caller's scope for any of the permissions?"""
        from people.scope import in_scope
        return who is not None and any(in_scope(getattr(who, "person", who), p, self.ab_a.pk) for p in perms)

    def test_every_route_by_every_caller(self):
        recipes = self.recipes()
        routes = api_routes()
        unknown = [p for p, _ in routes if p not in recipes]
        self.assertEqual(unknown, [], f"routes with no sweep recipe (add their refused calls): {unknown}")
        object_routes = {"api/v1/records/<str:record_id>/state", "api/v1/records/<str:record_id>/morning-report",
                         "api/v1/records/<str:record_id>/ledger", "api/v1/manager/alerts/<str:alert_id>/ack",
                         "api/v1/manager/conflicts/<str:case_id>/settle", "api/v1/manager/corrections/<str:request_id>/approve",
                         "api/v1/manager/corrections/<str:request_id>/reject", "api/v1/manager/site-settings/set",
                         "api/v1/vet/records/<str:record_id>/decide", "api/v1/vet/records/<str:record_id>/confirm",
                         "api/v1/records/<str:record_id>/cars/<str:nc_id>/print",
                         "api/v1/records/<str:record_id>/cars/<str:nc_id>/withdraw", "api/v1/records/<str:record_id>/cars/<str:nc_id>/due-change",
                         "api/v1/records/<str:record_id>/cars/<str:nc_id>/review", "api/v1/records/<str:record_id>/cars/<str:nc_id>/correct",
                         "api/v1/records/<str:record_id>/c015",
                         "api/v1/vet/records/<str:record_id>/cars/<str:nc_id>/check", "api/v1/phone/fsa-people"}
        list_routes = {"api/v1/manager/today": "records", "api/v1/manager/alerts": "alerts", "api/v1/manager/conflicts": "conflicts",
                       "api/v1/manager/corrections": "corrections", "api/v1/cars/register": "rows"}
        checked = 0
        for pattern, view in routes:
            need = getattr(view, "required_permission", None)
            need = (need,) if isinstance(need, str) else tuple(need or ())
            for name, who in self.callers().items():
                self.client.logout()
                if who is not None:
                    self.client.force_login(who if not hasattr(who, "user") else who.user)
                person = getattr(who, "user", None) and who
                perms = permissions_of(person) if person is not None else set()
                allowed = view.__name__ in OPEN_ROUTES or bool(perms & set(need))
                for url, method, body in recipes[pattern]:
                    res = self.client.get(url) if method == "get" else self.client.post(url, body or {}, content_type="application/json")
                    checked += 1
                    with self.subTest(route=pattern, caller=name):
                        if not allowed:
                            self.assertIn(res.status_code, (401, 403), f"{name} on {pattern}: {res.status_code}")
                            continue
                        self.assertNotIn(res.status_code, (500,), f"{name} on {pattern}")
                        if pattern in object_routes:
                            if self.in_scope(person, need):
                                self.assertNotIn(res.status_code, (401, 403), f"{name} in scope on {pattern}: {res.status_code}")
                            else:
                                self.assertIn(res.status_code, (403, 404), f"{name} OUT of scope on {pattern}: {res.status_code}")
                        elif pattern in list_routes:
                            self.assertEqual(res.status_code, 200)
                            items = res.json()[list_routes[pattern]]
                            mine = [x for x in items if x.get("record_id") == self.rid]
                            if not self.in_scope(person, need):
                                self.assertEqual(mine, [], f"{name} sees record A on {pattern}")
                            else:
                                self.assertTrue(mine, f"{name} should see record A on {pattern}")
        self.assertGreater(checked, 200)

    def test_the_fsa_people_list_holds_no_name_outside_the_callers_abattoir(self):
        """PICKLIST: whoever may call the route gets ONLY his own abattoir's people, never the caller himself, never more than id, name, role."""
        for name, who in self.callers().items():
            self.client.logout()
            if who is not None:
                self.client.force_login(who if not hasattr(who, "user") else who.user)
            res = self.client.get("/api/v1/phone/fsa-people")
            with self.subTest(caller=name):
                if res.status_code != 200:
                    self.assertIn(res.status_code, (401, 403))
                    continue
                body = res.json()
                person = getattr(who, "user", None) and who
                from people.scope import abattoirs_in_scope
                mine = {str(x) for x in abattoirs_in_scope(person, "sync.morning").values_list("pk", flat=True)}
                self.assertTrue(set(body["abattoirs"]) <= mine, name)
                for rows in body["abattoirs"].values():
                    for x in rows:
                        self.assertEqual(set(x), {"person_id", "display_name", "role"})
                        self.assertNotEqual(x["person_id"], str(person.pk))

    def test_the_sync_refuses_out_of_scope_work_message_by_message(self):
        r = results(sync(self, self.insp3, self.dev3, [entry_msg(self, self.rid, "pre.floor", 1, {"answer": "yes"})]))[0]
        self.assertEqual(r["reason_code"], "wrong_abattoir")
