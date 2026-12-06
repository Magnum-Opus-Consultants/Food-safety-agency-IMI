"""GET /api/healthz: "am I alive, and can I reach my database" - and nothing else."""
import datetime
from unittest import mock

from django.db.utils import ConnectionHandler
from django.test import SimpleTestCase

from core.version import VERSION
from core.views import database_is_up


class HealthzTests(SimpleTestCase):
    databases = {"default"}

    def test_answers_ok_when_database_is_up(self):
        res = self.client.get("/api/healthz")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res["Content-Type"].startswith("application/json"))
        self.assertEqual(res["Cache-Control"], "no-store")
        body = res.json()
        self.assertEqual(sorted(body), ["db", "ok", "time", "version"])
        self.assertIs(body["ok"], True)
        self.assertIs(body["db"], True)
        self.assertEqual(body["version"], VERSION)
        t = datetime.datetime.fromisoformat(body["time"].replace("Z", "+00:00"))
        self.assertLess(abs((datetime.datetime.now(datetime.timezone.utc) - t).total_seconds()), 10)

    def test_503_without_error_text_when_database_is_down(self):
        with mock.patch("core.views.database_is_up", return_value=False):
            res = self.client.get("/api/healthz")
        self.assertEqual(res.status_code, 503)
        body = res.json()
        self.assertEqual(sorted(body), ["db", "ok", "time", "version"])
        self.assertIs(body["ok"], False)
        self.assertIs(body["db"], False)

    def test_only_get_is_allowed(self):
        for method in ("post", "put", "patch", "delete"):
            res = getattr(self.client, method)("/api/healthz")
            self.assertEqual(res.status_code, 405, method)

    def test_no_sign_in_needed_but_everything_else_needs_it(self):
        # Deny by default: an unknown route is 404, and the framework's default for any API view is "signed in only".
        from django.conf import settings
        self.assertEqual(settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"],
                         ["core.access.RouteRequires"])   # item 6: the route registry (was IsAuthenticated in item 1)
        self.assertEqual(self.client.get("/api/nothing-here").status_code, 404)

    def test_check_function_sees_a_real_unreachable_database(self):
        handler = ConnectionHandler({"default": self._cfg(port=1)})
        self.assertIs(database_is_up(handler["default"]), False)

    def test_check_function_sees_a_wrong_password(self):
        from django.conf import settings
        handler = ConnectionHandler({"default": self._cfg(password="definitely-wrong")})
        self.assertIs(database_is_up(handler["default"]), False)

    def _cfg(self, **over):
        from django.conf import settings
        cfg = dict(settings.DATABASES["default"])
        cfg.setdefault("OPTIONS", {})
        cfg["OPTIONS"] = {**cfg["OPTIONS"], "connect_timeout": 2}
        cfg.update({("PORT" if k == "port" else "PASSWORD"): v for k, v in over.items()})
        return cfg
