"""Item 6: deny by default. Every API route declares the permission it needs; a route with none stops the program
from starting (a system check); only the listed open doors answer a signed-out caller."""
from django.core.checks import run_checks
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import get_resolver
from rest_framework.views import APIView

from core.access import OPEN_ROUTES, RouteRequires, api_routes, check_routes_declare_permissions


class RegistryTests(SimpleTestCase):
    def test_every_api_route_declares_a_permission_or_is_a_listed_open_door(self):
        routes = api_routes()
        self.assertGreater(len(routes), 5)
        for pattern, view in routes:
            name = view.__name__
            if name in OPEN_ROUTES:
                continue
            self.assertTrue(getattr(view, "required_permission", None), f"{pattern} ({name}) declares no permission")

    def test_the_open_doors_are_exactly_these(self):
        # real sign-in S3 (19 Nov 2026): the set-up code route is a fifth open door, on purpose (design 2.5)
        self.assertEqual(set(OPEN_ROUTES), {"Healthz", "Readyz", "LoginView", "CsrfView", "SetupCodeView"})

    def test_the_default_permission_is_the_registry(self):
        from django.conf import settings
        self.assertEqual(settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"], ["core.access.RouteRequires"])

    def test_a_route_without_a_permission_is_a_start_up_error(self):
        class Naked(APIView):
            pass
        errors = check_routes_declare_permissions(extra=[("api/v1/naked", Naked)])
        self.assertTrue(any("naked" in e.msg for e in errors))
        self.assertTrue(all(e.level >= 40 for e in errors))      # ERROR: runserver refuses to start

    def test_the_real_routes_pass_the_start_up_check(self):
        self.assertEqual([e for e in run_checks() if e.id and e.id.startswith("imi.")], [])


class SignedOutSweepTests(TestCase):
    def test_every_closed_route_refuses_a_signed_out_caller(self):
        for pattern, view in api_routes():
            if view.__name__ in OPEN_ROUTES:
                continue
            url = "/" + pattern.replace("<str:form_code>", "RM-MORNING").replace("<int:version_no>", "1") \
                .replace("<str:record_id>", "00000000-0000-0000-0000-000000000000").replace("<str:alert_id>", "00000000-0000-0000-0000-000000000000") \
                .replace("<str:case_id>", "00000000-0000-0000-0000-000000000000").replace("<str:request_id>", "00000000-0000-0000-0000-000000000000") \
                .replace("<str:nc_id>", "00000000-0000-0000-0000-000000000000")
            for method in ("get", "post"):
                r = getattr(self.client, method)(url, content_type="application/json") if method == "post" else self.client.get(url)
                with self.subTest(url=url, method=method):
                    self.assertIn(r.status_code, (401, 403, 405), r.status_code)
