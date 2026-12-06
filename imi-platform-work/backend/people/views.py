"""Sign-in routes and the person's set-up. No password, code or token is ever logged; an ID-number login only by its last 4 digits.
Which door is open (development on made-up data, the pilot on real data, or none) is decided in people.signin."""
import logging

from django.contrib.auth import authenticate, login, logout
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from formdefs.loader import current_version
from .site_settings import numbers_for
from .auth import PHONE_PERMISSION, TOO_OLD, new_phone_session, person_may_sign_in, phone_page_ok, record_attempt, too_many_failures
from .ids import mask_login, normalise_login
from .models import Device, Person
from .scope import abattoirs_in_scope, current_assignments, permissions_of
from .signin import open_door, person_fits_door

log = logging.getLogger("imi.auth")
LOGIN_KEYS = {"login_name", "password", "client", "device_label"}
REFUSED = {"detail": "Sign-in refused: the login name or the password is not right, or the account is switched off."}


class LoginView(APIView):
    permission_classes = [AllowAny]          # an open door: listed in core.access.OPEN_ROUTES
    authentication_classes = []
    http_method_names = ["post", "options"]

    def post(self, request):
        door, why = open_door()
        if door is None:
            return Response({"detail": why}, status=503)
        d = request.data
        if not isinstance(d, dict) or set(d) - LOGIN_KEYS or not isinstance(d.get("login_name"), str) \
                or not isinstance(d.get("password"), str) or d.get("client") not in ("phone", "web"):
            return Response({"detail": "the sign-in does not have the agreed shape"}, status=422)
        if d["client"] == "phone" and not phone_page_ok(request._request):      # fix batch 8 (P2-A): the older phone page
            return Response(TOO_OLD, status=426)
        name = normalise_login(d["login_name"])[:150]     # fix batch 7 (P2-2): "8001 0150-0908 7" is the ID number
        if too_many_failures(name, request._request):
            log.info("sign-in slowed down for %s", mask_login(name))          # never a full ID number in a log line
            return Response({"detail": "Too many wrong tries. Wait 15 minutes."}, status=429)
        user = authenticate(request._request, username=name, password=d["password"])
        person = getattr(user, "person", None) if user is not None else None
        if not person_may_sign_in(person) or not person_fits_door(door, person):
            record_attempt(name, False, request._request)
            log.info("sign-in refused for %s", mask_login(name))
            return Response(REFUSED, status=401)
        # D5: a phone token is for inspectors only. Checked BEFORE the sign-in is recorded (27 Nov 2026, test site log check: a manager's
        # refused phone sign-in was stored as a successful sign-in and shown as their "last sign-in"). The password was right, so it is not
        # counted as a wrong try either.
        if d["client"] == "phone" and PHONE_PERMISSION not in permissions_of(person):
            log.info("phone sign-in refused for %s: not an inspector (managers use the office website)", mask_login(name))
            return Response({"detail": "Phone sign-in is for inspectors. Managers sign in on the manager page."}, status=403)
        record_attempt(name, True, request._request)
        log.info("signed in: %s (%s)", mask_login(name), d["client"])
        if d["client"] == "phone":
            dev, tok = new_phone_session(person, d.get("device_label"))
            return Response({"token": tok, "device_id": str(dev.device_id), **_me(person)}, headers={"Cache-Control": "no-store"})
        login(request._request, user)
        request._request.session["imi_last_seen"] = timezone.now().timestamp()
        request._request.session["imi_login_at"] = timezone.now().timestamp()      # the 8-hour end counts from here
        return Response(_me(person), headers={"Cache-Control": "no-store"})


@method_decorator(ensure_csrf_cookie, name="get")
class CsrfView(APIView):
    """Gives the manager page its CSRF cookie (the per-page request token for writes)."""
    permission_classes = [AllowAny]
    authentication_classes = []
    http_method_names = ["get", "options"]

    def get(self, request):
        return Response({"ok": True}, headers={"Cache-Control": "no-store"})


def _me(person):
    return {
        # fix batch 7 (P2-1, Fable 23 Nov 2026): never the login name itself (it may be the person's ID number, and a shared phone showed
        # it to the next person). The phone keys its work on person_id; login_hint is what any screen shows (last 4 of an ID number).
        "person_id": str(person.person_id), "login_hint": mask_login(person.login_name),
        "display_name": person.display_name,
        "roles": sorted({a.role_id for a in current_assignments(person)}),
        "assignments": [{"role": a.role_id, "scope_type": a.scope_type, "scope_value": a.scope_value} for a in current_assignments(person)],
        "permissions": sorted(permissions_of(person)),
    }


class MeView(APIView):
    http_method_names = ["get", "options"]
    required_permission = ("setup.read", "health.read", "record.read", "sync.morning")

    def get(self, request):
        return Response(_me(request.user.person), headers={"Cache-Control": "no-store"})


class LogoutView(APIView):
    http_method_names = ["post", "options"]
    required_permission = ("setup.read", "health.read", "record.read", "sync.morning")

    def post(self, request):
        s = getattr(request._request, "imi_session", None)
        if s is not None:                       # the phone's sign-out: its pass AND its device end now (a new sign-in registers it again)
            now = timezone.now()
            type(s).objects.filter(pk=s.pk).update(revoked_at=now)
            if s.device_id is not None:
                Device.objects.filter(pk=s.device_id, revoked_at__isnull=True).update(revoked_at=now)
        logout(request._request)
        return Response({"ok": True})


class SetupView(APIView):
    """The person's abattoirs (chiller count, tier, lines) and the form version new days open on. Filtered by scope.

    Production (spec 29 Nov 2026): per abattoir its `tier` (low / medium / high: which Production checks), `species_group` and `lines`
    [{line_no, name, species}] in line_no order (a Production entry names its line by line_no); and the Production definition's
    version_no, so the phone keeps the definition offline and fetches it again (GET /api/v1/production/definition) when the number moves:
    in `forms["RM-PRODUCTION"]` (as the Morning form) and in `production_definitions` by species group. And per abattoir its `vets`: the
    abattoir's vet list as ledger/vet.py vet_list gives it (with and without a login), for "Record the vet's decision" (vet.marked)."""
    http_method_names = ["get", "options"]
    required_permission = "setup.read"

    def get(self, request):
        from ledger import proddef
        from ledger.vet import vet_list
        person = request.user.person
        abs_ = abattoirs_in_scope(person, "setup.read").filter(active=True).order_by("code").prefetch_related("lines")
        cur = current_version("RM-MORNING")
        prod = proddef.summary()
        return Response({
            "person": _me(person),
            "abattoirs": [{"abattoir_id": str(a.abattoir_id), "code": a.code, "name": a.name, "species_group": a.species_group,
                           "province": a.province, "chiller_count": a.chiller_count, "tier": a.tier,
                           "lines": [{"line_no": l.line_no, "name": l.name, "species": l.species}
                                     for l in sorted(a.lines.all(), key=lambda x: x.line_no)],
                           "vets": [{"person_id": str(v.person_id), "display_name": v.display_name, "has_login": bool(v.has_login)}
                                    for v in vet_list(a)]} for a in abs_],
            "forms": {"RM-MORNING": {"version_no": cur.version_no, "form_version_id": str(cur.pk)} if cur else None,
                      "RM-PRODUCTION": ({"version_no": prod["red_meat"]["version_no"], "species_group": "red_meat",
                                         "definition_url": "/api/v1/production/definition?species_group=red_meat"}
                                        if "red_meat" in prod else None)},
            "production_definitions": prod,
            # form v2 (R19, R20): today's numbers per abattoir, for a day the phone opens with no signal (the server's snapshot wins)
            "site_settings": {str(a.abattoir_id): numbers_for(a, cur) for a in abs_} if cur else {},
        }, headers={"Cache-Control": "no-store"})
