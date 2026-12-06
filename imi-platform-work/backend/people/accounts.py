"""Accounts: who may see and manage whose account (real sign-in, design 19 Nov 2026 section 2.8, with Louis's answers of 19 Nov 2026:
"regional managers/assistant regional managers - inspectors; imi manager - all and ceo - everyone").

WHO MAY MANAGE WHOM (people.accounts.MANAGERS_OF; 'accounts.manage' in the role table, people/0112):
- regional manager (rm) and assistant regional manager (arm): INSPECTORS whose every live assignment is at an abattoir in their own
  province: create, switch off and on, give a set-up code, cancel a phone, give and end abattoir assignments inside the province.
- IMI manager: every account except a CEO's (national).          - CEO: every account (national).
- vets: the IMI manager and the CEO (ASSUMPTION: Louis named only inspectors for the regional managers).
- head office: reads the accounts (accounts.read), manages none.  - nobody: his own account (no code, role or switch for oneself).
A person with no live assignment can be managed only nationally. A manager gives only a role he could manage, inside his own area.

S1: the warning line after many wrong sign-in tries (never a lock), for whoever may read the accounts in that area.
"""
import datetime
import re
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from .auth import WARN_LIMIT, WARN_WINDOW
from .history import account_change, history_of
from .ids import attempt_key, login_name_problem, mask_login, normalise_digits
from .models import Abattoir, AppRole, Assignment, Device, LoginAttempt, LoginSession, Person, SetupCode
from .scope import roles_with

NO_STORE = {"Cache-Control": "no-store"}


def _today():
    return timezone.localdate()


def live_assignments(person, on=None):
    """The assignments that have not ended (current, or starting later): what a person IS, for deciding who manages him."""
    on = on or _today()
    return Assignment.objects.filter(person=person).filter(Q(valid_to__isnull=True) | Q(valid_to__gte=on))


def covers(actor_assignment, scope_type, scope_value):
    """Does the actor's assignment cover an assignment at (scope_type, scope_value)? National covers everything; a province covers that
    province and its abattoirs; an abattoir covers only itself."""
    a = actor_assignment
    if a.scope_type == "national":
        return True
    if a.scope_type == "province":
        if scope_type == "province":
            return scope_value == a.scope_value
        if scope_type == "abattoir":
            return Abattoir.objects.filter(code=scope_value, province=a.scope_value).exists()
        return False
    if a.scope_type == "abattoir":
        return scope_type == "abattoir" and scope_value == a.scope_value
    return False


def readable_people(actor):
    """People whose account the actor may READ: at least one assignment (ever) inside an area the actor holds 'accounts.read' for.
    A person with no assignment at all is seen only nationally."""
    mine = roles_with(actor, "accounts.read")
    if not mine:
        return Person.objects.none()
    if any(a.scope_type == "national" for a in mine):
        return Person.objects.all()
    ids = set()
    for asg in Assignment.objects.all().only("person_id", "scope_type", "scope_value"):
        if any(covers(a, asg.scope_type, asg.scope_value) for a in mine):
            ids.add(asg.person_id)
    return Person.objects.filter(pk__in=ids)


def signin_warnings(actor):
    """One line per readable account with WARN_LIMIT or more wrong sign-in tries in the last 24 hours. Never an e-mail (ruling D6)."""
    since = timezone.now() - WARN_WINDOW
    people = list(readable_people(actor).exclude(pk=actor.pk).only("person_id", "login_name", "display_name"))
    by_key = {attempt_key(p.login_name): p for p in people}
    counts = (LoginAttempt.objects.filter(ok=False, at__gte=since, login_name__in=list(by_key))
              .values("login_name").annotate(n=Count("id")))
    out = []
    for c in counts:
        if c["n"] >= WARN_LIMIT:
            p = by_key[c["login_name"]]
            out.append({"person_id": str(p.pk), "display_name": p.display_name, "login_hint": mask_login(p.login_name),
                        "wrong_tries_24h": c["n"],
                        "text": f"Many wrong sign-in tries for {p.display_name}: {c['n']} in the last 24 hours. Check with the person."})
    return sorted(out, key=lambda x: (-x["wrong_tries_24h"], x["display_name"]))


class SignInWarningsView(APIView):
    """GET /api/v1/manager/accounts/warnings: the lines for the office page (S1)."""
    http_method_names = ["get", "options"]
    required_permission = "accounts.read"

    def get(self, request):
        return Response({"lines": signin_warnings(request.user.person)}, headers=NO_STORE)


# ---------------------------------------------------------------- the rules (S2)

MANAGE = "accounts.manage"
NATIONAL_MANAGERS = {"imi_manager", "ceo"}
MANAGERS_OF = {"inspector": {"arm", "rm", "imi_manager", "ceo"}, "ceo": {"ceo"}}       # every other role: NATIONAL_MANAGERS
# Where each role may be given (the database already holds a vet to one abattoir; the inspector likewise, design 2.8 point 5).
ROLE_SCOPES = {"inspector": {"abattoir"}, "veterinarian": {"abattoir"}, "abattoir_manager": {"abattoir"},
               "arm": {"province"}, "rm": {"province"}, "peo": {"province"},
               "imi_manager": {"national"}, "ho": {"national"}, "ceo": {"national"}, "caretaker": {"national"}, "neo": {"national"},
               "industry": {"abattoir"}}   # security review 30 Nov 2026 (H1): an abattoir company sees its own abattoir only
REASON_MIN, REASON_MAX = 3, 500


def managers_of(role):
    return MANAGERS_OF.get(role, NATIONAL_MANAGERS)


class Refused(Exception):
    def __init__(self, status, code, detail):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail

    def response(self):
        return Response({"detail": self.detail, "code": self.code}, status=self.status, headers=NO_STORE)


def may_give(actor, role, scope_type, scope_value):
    """May the actor give this role at this place (or manage someone who holds it there)?"""
    return any(a.role_id in managers_of(role) and covers(a, scope_type, scope_value) for a in roles_with(actor, MANAGE))


def may_manage(actor, target):
    """The actor may manage the target: never himself; every live assignment of the target inside the actor's power; no live assignment
    at all: national managers only."""
    if actor is None or target is None or actor.pk == target.pk:
        return False
    live = list(live_assignments(target))
    if not live:
        return any(a.role_id in NATIONAL_MANAGERS and a.scope_type == "national" for a in roles_with(actor, MANAGE))
    return all(may_give(actor, x.role_id, x.scope_type, x.scope_value) for x in live)


def database_is_real():
    """The database's own mark (S5): a new person is made real only in a database marked real (and the database refuses otherwise)."""
    from .dbkind import current_kind
    return current_kind() == "real"


INVENTED_MARKS = ("(invented)", "(practice)")


def display_name_problem(name, real):
    if not isinstance(name, str) or not (2 <= len(name.strip()) <= 200):
        return "a display name is 2 to 200 characters"
    marked = any(m in name for m in INVENTED_MARKS)
    if real and marked:
        return "this database holds real people: a name marked (invented) or (practice) does not belong here"
    if not real and not marked:
        return "this database holds made-up people only: end the display name with (invented)"
    return None


def _reason(d):
    r = d.get("reason") if isinstance(d, dict) else None
    if not isinstance(r, str) or not (REASON_MIN <= len(r.strip()) <= REASON_MAX):
        raise Refused(422, "reason_needed", f"give a reason ({REASON_MIN} to {REASON_MAX} characters)")
    return r.strip()


def _shape(d, allowed, required=()):
    if not isinstance(d, dict) or set(d) - set(allowed) or any(k not in d for k in required):
        raise Refused(422, "bad_shape", "the request does not have the agreed shape")


def _date(v, field):
    if v in (None, ""):
        return None
    try:
        return datetime.date.fromisoformat(v)
    except (TypeError, ValueError):
        raise Refused(422, "bad_date", f"{field} must be a date written as YYYY-MM-DD")


def check_role_and_place(actor, role, scope_type, scope_value):
    if not isinstance(role, str) or not AppRole.objects.filter(pk=role).exists():
        raise Refused(422, "role_unknown", "that role does not exist")
    if scope_type not in ROLE_SCOPES.get(role, set()):
        raise Refused(422, "scope_not_allowed", f"the role {role} is given at {' or '.join(sorted(ROLE_SCOPES.get(role, set()))) or 'no'} level")
    scope_value = scope_value if isinstance(scope_value, str) else ""
    if scope_type == "national":
        scope_value = ""
    elif scope_type == "abattoir" and not Abattoir.objects.filter(code=scope_value, active=True).exists():
        raise Refused(422, "abattoir_unknown", "no active abattoir has that code")
    elif scope_type == "province" and not Abattoir.objects.filter(province=scope_value).exists():
        raise Refused(422, "province_unknown", "no abattoir is in a province of that name")
    if not may_give(actor, role, scope_type, scope_value):
        raise Refused(403, "role_not_yours_to_give", "you may not give that role in that place")
    return scope_value


# fix batch 7 (P3-9, Fable 23 Nov 2026): every id taken from the URL is checked as plain ASCII first. Python's isdigit(), int() and
# uuid.UUID() also take other scripts' digits ("\u00b2", Arabic-Indic): that gave a 500, or found a real person through an odd spelling.
ASCII_UUID = re.compile(r"[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}")
ASCII_INT = re.compile(r"[0-9]{1,18}")


def url_uuid(value):
    """The uuid in the URL, or None when it is not plain ASCII hex in the uuid shape."""
    v = str(value)
    return uuid.UUID(v) if v.isascii() and ASCII_UUID.fullmatch(v) else None


def url_int(value):
    """The whole number in the URL, or None when it is not 1 to 18 plain ASCII digits."""
    v = str(value)
    return int(v) if v.isascii() and ASCII_INT.fullmatch(v) else None


def _target(actor, person_id, manage=False):
    pid = url_uuid(person_id)
    if pid is None:
        raise Refused(404, "not_found", "no such person in your area")
    t = readable_people(actor).filter(pk=pid).select_related("user").first()
    if t is None:
        raise Refused(404, "not_found", "no such person in your area")
    if manage:
        if t.pk == actor.pk:
            raise Refused(403, "not_yourself", "nobody manages his own account; ask another manager")
        if not may_manage(actor, t):
            raise Refused(403, "not_permitted", "you may not manage this person's account")
    return t


def cancel_phones_and_sessions(person, now=None):
    """Every phone pass and every phone of the person ends now (office sessions end through the switch or the password change)."""
    now = now or timezone.now()
    LoginSession.objects.filter(person=person, revoked_at__isnull=True).update(revoked_at=now)
    Device.objects.filter(person=person, revoked_at__isnull=True).update(revoked_at=now)


def summary(actor, p):
    today = timezone.localdate()
    rows = list(Assignment.objects.filter(person=p).order_by("valid_from", "id"))
    cur = {a.pk for a in rows if _current(a, today)}          # by date (shown also for a switched-off person)
    last = LoginAttempt.objects.filter(login_name=attempt_key(p.login_name), ok=True).aggregate(m=Max("at"))["m"]
    return {
        "person_id": str(p.pk), "display_name": p.display_name, "login_hint": mask_login(p.login_name),
        "active": p.active and p.user.is_active, "has_login": p.has_login, "is_invented": p.is_invented,
        "roles": sorted({a.role_id for a in rows if a.pk in cur}),
        "assignments": [{"assignment_id": a.pk, "role": a.role_id, "scope_type": a.scope_type, "scope_value": a.scope_value,
                         "valid_from": a.valid_from.isoformat() if a.valid_from else None,
                         "valid_to": a.valid_to.isoformat() if a.valid_to else None, "current": a.pk in cur} for a in rows],
        "phones_active": Device.objects.filter(person=p, revoked_at__isnull=True).count(),
        "last_sign_in": last.isoformat() if last else None,
        "may_manage": may_manage(actor, p),
    }


def _current(a, today):
    return (a.valid_from is None or a.valid_from <= today) and (a.valid_to is None or a.valid_to >= today)


def detail(actor, p):
    from .setupcodes import live_code_status
    out = summary(actor, p)
    out["setup_code"] = live_code_status(p)
    out["phones"] = [{"device_id": str(d.pk), "label": d.label, "registered_at": d.registered_at.isoformat(),
                      "revoked_at": d.revoked_at.isoformat() if d.revoked_at else None,
                      "last_used": _last_used(d)} for d in Device.objects.filter(person=p).order_by("-registered_at")]
    out["history"] = history_of(p.pk)
    return out


def _last_used(device):
    m = LoginSession.objects.filter(device=device).aggregate(m=Max("last_seen_at"))["m"]
    return m.isoformat() if m else None


def options(actor):
    """What the caller may give, and where: for the office page's forms."""
    abattoirs = list(Abattoir.objects.filter(active=True).order_by("code").values_list("code", "province", "name"))
    provinces = sorted({p for _, p, _ in abattoirs})
    out = []
    for role in AppRole.objects.order_by("role_code").values_list("role_code", flat=True):
        for st in sorted(ROLE_SCOPES.get(role, set())):
            if st == "national":
                choices = [""] if may_give(actor, role, st, "") else []
            elif st == "province":
                choices = [p for p in provinces if may_give(actor, role, st, p)]
            else:
                choices = [c for c, _, _ in abattoirs if may_give(actor, role, st, c)]
            if choices:
                out.append({"role": role, "scope_type": st, "choices": choices})
    return {"may_give": out, "abattoirs": [{"code": c, "province": p, "name": n} for c, p, n in abattoirs]}


# ---------------------------------------------------------------- the routes (S2)

class _AccountView(APIView):
    def handle_exception(self, exc):
        if isinstance(exc, Refused):
            return exc.response()
        return super().handle_exception(exc)


class AccountListView(_AccountView):
    """GET manager/accounts: the people whose account the caller may read."""
    http_method_names = ["get", "options"]
    required_permission = "accounts.read"

    def get(self, request):
        me = request.user.person
        people = readable_people(me).select_related("user").order_by("display_name", "person_id")
        return Response({"people": [summary(me, p) for p in people]}, headers=NO_STORE)


class AccountOptionsView(_AccountView):
    """GET manager/accounts/options: the roles and places the caller may give."""
    http_method_names = ["get", "options"]
    required_permission = "accounts.read"

    def get(self, request):
        return Response(options(request.user.person), headers=NO_STORE)


class AccountDetailView(_AccountView):
    """GET manager/accounts/<person_id>: one person, with phones, roles (ended ones too), set-up code status and history."""
    http_method_names = ["get", "options"]
    required_permission = "accounts.read"

    def get(self, request, person_id):
        me = request.user.person
        return Response(detail(me, _target(me, person_id)), headers=NO_STORE)


class AccountCreateView(_AccountView):
    """POST manager/accounts/new {login_name, display_name, role, scope_type, scope_value, valid_from?, has_login?, reason}.
    The person is made with NO usable password: the manager then gives a set-up code."""
    http_method_names = ["post", "options"]
    required_permission = MANAGE
    KEYS = {"login_name", "display_name", "role", "scope_type", "scope_value", "valid_from", "has_login", "reason"}

    def post(self, request):
        me = request.user.person
        d = request.data
        _shape(d, self.KEYS, ("login_name", "display_name", "role", "scope_type", "reason"))
        reason = _reason(d)
        login = normalise_digits(d["login_name"])           # fix batch 7 (P2-2): an ID number typed with spaces or dashes
        problem = login_name_problem(login)
        if problem:
            raise Refused(422, "login_name_invalid", problem)
        real = database_is_real()
        problem = display_name_problem(d["display_name"], real)
        if problem:
            raise Refused(422, "display_name_kind", problem)
        has_login = d.get("has_login", True)
        if not isinstance(has_login, bool) or (has_login is False and d["role"] != "veterinarian"):
            raise Refused(422, "has_login_only_for_vets", "only a vet may be listed without a login")
        scope_value = check_role_and_place(me, d["role"], d["scope_type"], d.get("scope_value", ""))
        vf = _date(d.get("valid_from"), "valid_from")
        if Person.objects.filter(login_name__iexact=login).exists() or get_user_model().objects.filter(username=login.lower()).exists():
            raise Refused(409, "login_name_taken", "that login name is already in use")
        try:
            with account_change(me, reason):
                p = Person.create_with_user(login, d["display_name"].strip(), password=None, is_invented=not real, has_login=has_login)
                Assignment.objects.create(person=p, role_id=d["role"], scope_type=d["scope_type"], scope_value=scope_value, valid_from=vf)
        except IntegrityError:
            raise Refused(409, "login_name_taken", "that login name is already in use")
        return Response(detail(me, p), status=201, headers=NO_STORE)


class _ManageView(_AccountView):
    http_method_names = ["post", "options"]
    required_permission = MANAGE


class SwitchOffView(_ManageView):
    """POST manager/accounts/<person_id>/switch-off {reason}: both switches off, every phone and pass and his live set-up code
    cancelled, at once."""

    def post(self, request, person_id):
        me = request.user.person
        _shape(request.data, {"reason"}, ("reason",))
        reason = _reason(request.data)
        t = _target(me, person_id, manage=True)
        if not t.active and not t.user.is_active:
            raise Refused(409, "already_off", "this account is already switched off")
        with account_change(me, reason):
            Person.objects.filter(pk=t.pk).update(active=False)
            get_user_model().objects.filter(pk=t.user_id).update(is_active=False)
            cancel_phones_and_sessions(t)
            # fix batch 7 (P3-5, Fable 23 Nov 2026): his live set-up code dies too (switched on again within 24 hours it would work
            # again). The database writes the history line 'setup_code_cancelled' with this switch-off's reason (people/0116).
            SetupCode.objects.filter(person=t, used_at__isnull=True, cancelled_at__isnull=True).update(cancelled_at=timezone.now())
        t.refresh_from_db()
        return Response(detail(me, t), headers=NO_STORE)


class SwitchOnView(_ManageView):
    """POST manager/accounts/<person_id>/switch-on {reason}: both switches on again (phones stay cancelled; a set-up code or the
    password signs the person in again)."""

    def post(self, request, person_id):
        me = request.user.person
        _shape(request.data, {"reason"}, ("reason",))
        reason = _reason(request.data)
        t = _target(me, person_id, manage=True)
        if t.active and t.user.is_active:
            raise Refused(409, "already_on", "this account is already switched on")
        with account_change(me, reason):
            Person.objects.filter(pk=t.pk).update(active=True)
            get_user_model().objects.filter(pk=t.user_id).update(is_active=True)
        t.refresh_from_db()
        return Response(detail(me, t), headers=NO_STORE)


class CancelPhoneView(_ManageView):
    """POST manager/accounts/<person_id>/phones/<device_id>/cancel {reason}: a lost or replaced phone, cut off at once."""

    def post(self, request, person_id, device_id):
        me = request.user.person
        _shape(request.data, {"reason"}, ("reason",))
        reason = _reason(request.data)
        t = _target(me, person_id, manage=True)
        did = url_uuid(device_id)
        if did is None:
            raise Refused(404, "not_found", "no such phone for this person")
        dev = Device.objects.filter(pk=did, person=t).first()
        if dev is None:
            raise Refused(404, "not_found", "no such phone for this person")
        if dev.revoked_at is not None:
            raise Refused(409, "already_cancelled", "this phone is already cancelled")
        now = timezone.now()
        with account_change(me, reason):
            Device.objects.filter(pk=dev.pk).update(revoked_at=now)
            LoginSession.objects.filter(device=dev, revoked_at__isnull=True).update(revoked_at=now)
        return Response(detail(me, t), headers=NO_STORE)


class GiveRoleView(_ManageView):
    """POST manager/accounts/<person_id>/roles {role, scope_type, scope_value, valid_from?, reason}: e.g. one more abattoir."""
    KEYS = {"role", "scope_type", "scope_value", "valid_from", "reason"}

    def post(self, request, person_id):
        me = request.user.person
        d = request.data
        _shape(d, self.KEYS, ("role", "scope_type", "reason"))
        reason = _reason(d)
        t = _target(me, person_id, manage=True)
        scope_value = check_role_and_place(me, d["role"], d["scope_type"], d.get("scope_value", ""))
        vf = _date(d.get("valid_from"), "valid_from")
        if live_assignments(t).filter(role_id=d["role"], scope_type=d["scope_type"], scope_value=scope_value).exists():
            raise Refused(409, "already_given", "the person already holds that role there")
        with account_change(me, reason):
            Assignment.objects.create(person=t, role_id=d["role"], scope_type=d["scope_type"], scope_value=scope_value, valid_from=vf)
        return Response(detail(me, t), status=201, headers=NO_STORE)


class EndRoleView(_ManageView):
    """POST manager/accounts/<person_id>/roles/<assignment_id>/end {valid_to?, reason}: the role ends (default: today). Never deleted."""

    def post(self, request, person_id, assignment_id):
        me = request.user.person
        d = request.data
        _shape(d, {"valid_to", "reason"}, ("reason",))
        reason = _reason(d)
        t = _target(me, person_id, manage=True)
        aid = url_int(assignment_id)
        a = Assignment.objects.filter(pk=aid, person=t).first() if aid is not None else None
        if a is None:
            raise Refused(404, "not_found", "no such role for this person")
        today = timezone.localdate()
        vt = _date(d.get("valid_to"), "valid_to") or today
        if a.valid_to is not None and a.valid_to < today:
            raise Refused(409, "already_ended", "this role has already ended")
        if vt < today or (a.valid_from is not None and vt < a.valid_from):
            raise Refused(422, "bad_date", "a role ends today or later, and not before it starts")
        with account_change(me, reason):
            Assignment.objects.filter(pk=a.pk).update(valid_to=vt)
        return Response(detail(me, t), headers=NO_STORE)
