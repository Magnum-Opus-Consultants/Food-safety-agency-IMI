"""The core permission sweep (core/tests/test_permission_sweep.py, item 15) run on this app's routes with the recipes to add there: every
caller of the sweep's world (signed out, bare user, inspectors, RMs, IMI manager, head office, caretaker, PEO, vets, CEO) on every
officecontent route. A refused caller gets 401/403; an allowed one never 401/403/500. The bodies are refused on purpose (400/404), so
the sweep changes nothing."""
import uuid

import core.tests.test_permission_sweep as sweep
from core.access import OPEN_ROUTES, api_routes
from people.scope import permissions_of

O = "/api/v1/office/officecontent/"


def recipes():
    return {
        "api/v1/office/officecontent/notes": [(O + "notes", "get", None)],
        "api/v1/office/officecontent/notes/add": [(O + "notes/add", "post", {"bad": 1})],
        "api/v1/office/officecontent/notes/file": [(O + f"notes/file?id={uuid.uuid4()}", "get", None)],
        "api/v1/office/officecontent/compliance": [(O + "compliance", "get", None)],
        "api/v1/office/officecontent/layouts": [(O + "layouts", "get", None)],
        "api/v1/office/officecontent/questions": [(O + "questions", "get", None)],
        "api/v1/office/officecontent/questions/save": [(O + "questions/save", "post", {"action": "bad"})],
        "api/v1/office/officecontent/texts/save": [(O + "texts/save", "post", {"bad": 1})],
    }


class OfficecontentSweep(sweep.PermissionSweep):
    # only this app's routes here; the core sweep's own tests run in core
    test_every_route_by_every_caller = None
    test_the_fsa_people_list_holds_no_name_outside_the_callers_abattoir = None
    test_the_sync_refuses_out_of_scope_work_message_by_message = None

    def test_every_officecontent_route_by_every_caller(self):
        mine = recipes()
        routes = [(p, v) for p, v in api_routes() if p.startswith("api/v1/office/officecontent/")]
        self.assertEqual(sorted(p for p, _ in routes), sorted(mine))
        checked = 0
        for pattern, view in routes:
            need = view.required_permission
            need = (need,) if isinstance(need, str) else tuple(need)
            for name, who in self.callers().items():
                self.client.logout()
                if who is not None:
                    self.client.force_login(who if not hasattr(who, "user") else who.user)
                person = getattr(who, "user", None) and who
                perms = permissions_of(person) if person is not None else set()
                allowed = view.__name__ in OPEN_ROUTES or bool(perms & set(need))
                for url, method, body in mine[pattern]:
                    res = self.client.get(url) if method == "get" else self.client.post(url, body or {}, content_type="application/json")
                    checked += 1
                    with self.subTest(route=pattern, caller=name):
                        if allowed:
                            self.assertNotIn(res.status_code, (401, 403, 500), f"{name} on {pattern}")
                        else:
                            self.assertIn(res.status_code, (401, 403), f"{name} on {pattern}: {res.status_code}")
        self.assertEqual(checked, len(mine) * len(self.callers()))
        # the sweep's PEO is refused Your input, Report layouts and Questions, and reads Compliance
        self.client.force_login(self.peo.user if hasattr(self.peo, "user") else self.peo)
        self.assertEqual(self.client.get(O + "notes").status_code, 403)
        self.assertEqual(self.client.get(O + "layouts").status_code, 403)
        self.assertEqual(self.client.get(O + "questions").status_code, 403)
        self.assertEqual(self.client.get(O + "compliance").status_code, 200)
