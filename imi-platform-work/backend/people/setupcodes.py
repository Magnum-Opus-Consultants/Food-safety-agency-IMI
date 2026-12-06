"""One-time set-up codes (real sign-in S3; design 2.5; Louis 19 Nov 2026).

A manager (or the first-account command on the server) gives a code. It is 8 characters from letters and digits that cannot be mixed
up (no 0/O, no 1/I/L), shown ONCE as "K7MP-3XQR", stored only as a PBKDF2 hash, works ONCE, and dies after 24 hours. A new code cancels
the earlier one. It is passed on by phone or face to face: never by SMS, WhatsApp or e-mail, and the program never mails it.
The person types his login name, the code and his own new password: the password is set, the code is used, and every phone and every
session he had is cancelled, in one transaction; then he is signed in. Wrong codes count as wrong sign-in tries.
"""
import datetime
import logging
import secrets

from django.contrib.auth import login
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .accounts import NO_STORE, Refused, _AccountView, _reason, _shape, _target, cancel_phones_and_sessions
from .auth import PHONE_PERMISSION, TOO_OLD, new_phone_session, phone_page_ok, record_attempt, too_many_failures
from .history import account_change
from .ids import mask_login, normalise_login
from .models import Person, SetupCode
from .scope import permissions_of
from .signin import open_door, person_fits_door

log = logging.getLogger("imi.auth")
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"       # no 0/O, no 1/I/L
CODE_LEN = 8
CODE_LIFE = datetime.timedelta(hours=24)
CODE_REFUSED = {"detail": "Refused: the login name or the set-up code is not right, the code is used or too old, or the account is "
                          "switched off. Ask your manager for a new code."}


def normalise(code):
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def make_code():
    raw = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))
    return raw, f"{raw[:4]}-{raw[4:]}"


def issue_code(person, issued_by=None, reason="", operator=""):
    """Cancel any live code of the person and make a new one. Returns (shown text, row). The text is never stored or logged."""
    raw, shown = make_code()
    now = timezone.now()
    with account_change(issued_by, reason, operator):
        SetupCode.objects.filter(person=person, used_at__isnull=True, cancelled_at__isnull=True).update(cancelled_at=now)
        row = SetupCode.objects.create(person=person, code_hash=make_password(raw), issued_by=issued_by, issued_at=now,
                                       expires_at=now + CODE_LIFE)
    return shown, row


def live_code(person, now=None):
    now = now or timezone.now()
    return SetupCode.objects.filter(person=person, used_at__isnull=True, cancelled_at__isnull=True, expires_at__gt=now).first()


def live_code_status(person):
    """For the office page: whether a code is waiting, never the code."""
    c = live_code(person)
    if c is None:
        return {"live": False}
    return {"live": True, "issued_at": c.issued_at.isoformat(), "expires_at": c.expires_at.isoformat(),
            "issued_by": c.issued_by.display_name if c.issued_by else "the server command"}


class IssueSetupCodeView(_AccountView):
    """POST manager/accounts/<person_id>/setup-code {reason}: the code, ONCE, in the answer (never again)."""
    http_method_names = ["post", "options"]
    required_permission = "accounts.manage"

    def post(self, request, person_id):
        me = request.user.person
        _shape(request.data, {"reason"}, ("reason",))
        reason = _reason(request.data)
        t = _target(me, person_id, manage=True)
        if not (t.active and t.user.is_active):
            raise Refused(409, "switched_off", "this account is switched off: switch it on first")
        if not t.has_login:
            raise Refused(409, "no_login", "this person is listed without a login")
        shown, row = issue_code(t, issued_by=me, reason=reason)
        return Response({"code": shown, "expires_at": row.expires_at.isoformat(), "person_id": str(t.pk), "display_name": t.display_name,
                         "login_hint": mask_login(t.login_name), "shown_once": True,
                         "say": "Give this code by phone or face to face. Never by SMS, WhatsApp or e-mail. It works once, for 24 hours."},
                        status=201, headers=NO_STORE)


class SetupCodeView(APIView):
    """POST auth/setup-code {login_name, code, new_password, client: phone|web, device_label?}: the person sets his OWN password with
    the code. An open door (listed in core.access.OPEN_ROUTES): the code is the proof; the wrong-tries waits apply."""
    permission_classes = [AllowAny]
    authentication_classes = []
    http_method_names = ["post", "options"]
    KEYS = {"login_name", "code", "new_password", "client", "device_label"}

    def post(self, request):
        door, why = open_door()
        if door is None:
            return Response({"detail": why}, status=503)
        d = request.data
        if not isinstance(d, dict) or set(d) - self.KEYS or not all(isinstance(d.get(k), str) for k in ("login_name", "code", "new_password")) \
                or d.get("client") not in ("phone", "web") or not isinstance(d.get("device_label", ""), str):
            return Response({"detail": "the request does not have the agreed shape"}, status=422)
        if d["client"] == "phone" and not phone_page_ok(request._request):      # fix batch 8 (P2-A): the older phone page
            return Response(TOO_OLD, status=426)
        name = normalise_login(d["login_name"])[:150]     # fix batch 7 (P2-2), as at the sign-in
        if too_many_failures(name, request._request):
            log.info("set-up code slowed down for %s", mask_login(name))
            return Response({"detail": "Too many wrong tries. Wait 15 minutes."}, status=429)
        person = Person.objects.select_related("user").filter(login_name__iexact=name).first()
        code = live_code(person) if person is not None else None
        if code is None:
            make_password(normalise(d["code"]))     # the same work as a real check, so the answer's time does not tell a name exists
        ok = (code is not None and person.active and person.has_login and person.user.is_active and person_fits_door(door, person)
              and check_password(normalise(d["code"]), code.code_hash))
        if not ok:
            record_attempt(name, False, request._request)
            log.info("set-up code refused for %s", mask_login(name))
            return Response(CODE_REFUSED, status=401)
        problems = []
        if normalise(d["new_password"]) == normalise(d["code"]):
            problems.append("The password may not be the set-up code.")
        try:
            validate_password(d["new_password"], user=person.user)
        except ValidationError as e:
            problems += list(e.messages)
        if problems:                              # the code is NOT used up, and this is not a wrong try: he types a better password
            return Response({"detail": "Choose another password.", "code": "password_rules", "problems": problems}, status=422)
        now = timezone.now()
        with account_change(person, "set own password with a set-up code"):
            n = SetupCode.objects.filter(pk=code.pk, used_at__isnull=True, cancelled_at__isnull=True).update(used_at=now)
            if n != 1:                             # used a moment ago by another call
                record_attempt(name, False, request._request)
                return Response(CODE_REFUSED, status=401)
            person.user.set_password(d["new_password"])
            person.user.save(update_fields=["password"])
            cancel_phones_and_sessions(person, now)
        record_attempt(name, True, request._request)
        log.info("password set with a set-up code: %s (%s)", mask_login(name), d["client"])
        from .views import _me
        if d["client"] == "phone":
            if PHONE_PERMISSION not in permissions_of(person):
                return Response({"ok": True, "signed_in": False, "detail": "Password set. Managers sign in on the office page."},
                                headers=NO_STORE)
            dev, tok = new_phone_session(person, d.get("device_label"))
            return Response({"ok": True, "signed_in": True, "token": tok, "device_id": str(dev.device_id), **_me(person)}, headers=NO_STORE)
        login(request._request, person.user)
        request._request.session["imi_last_seen"] = now.timestamp()
        request._request.session["imi_login_at"] = now.timestamp()
        return Response({"ok": True, "signed_in": True, **_me(person)}, headers=NO_STORE)
