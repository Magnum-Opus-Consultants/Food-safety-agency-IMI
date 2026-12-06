"""Sessions (design 03, 2.2): "given proof, return a person" lives in people.views (the sign-in doors); sessions, permissions and scope
do not depend on how the person proved who he is.

Phone: a random 256-bit bearer token; only its SHA-256 is stored; 30 days, sliding; tied to a registered device; and (real sign-in S1,
19 Nov 2026) never more than 90 days after the sign-in, however often it is used.
Web (manager page): Django's session cookie (HttpOnly, SameSite=Strict); 8 hours at most, 30 minutes idle.
Switched off (Person.active OR Django's own User.is_active false): every phone pass and every office session is refused on the next call.
Wrong tries: 5 per login name in 15 minutes, and 20 per caller address in 15 minutes, then a 15-minute wait. Never a permanent lock.
"""
import datetime
import hashlib
import secrets

from django.conf import settings
from django.utils import timezone
from rest_framework import authentication, exceptions

from .ids import attempt_key
from .models import Device, LoginAttempt, LoginSession
from .scope import permissions_of

PHONE_PERMISSION = "sync.morning"                   # the inspector's permission: only people who hold it get a phone token
MANAGER_PREFIX = "/api/v1/manager/"                 # the manager page's routes: web session only, never a phone token

PHONE_DAYS = 30
PHONE_MAX_DAYS = 90                                 # S1: the outer limit (design 2.7; the agent's recommendation, not ruled)
WEB_IDLE = datetime.timedelta(minutes=30)
FAIL_LIMIT, FAIL_WINDOW = 5, datetime.timedelta(minutes=15)     # ASSUMPTION (design section 6)
ADDRESS_FAIL_LIMIT = 20                             # S1 (design 2.6): per caller address, across all names, same 15 minutes
WARN_LIMIT, WARN_WINDOW = 10, datetime.timedelta(hours=24)       # S1: a line for the regional manager; never a lock
LOOPBACK = {"127.0.0.1", "::1"}

# Fix batch 8 (P2-A, Fable re-check 23 Nov 2026): the phone page's mark. The page from fix batch 7 on keys the phone's work on the person
# id; the OLDER page keyed it on login_name, which the server no longer sends, and then took every unsent message on the phone as its
# own. The new page sends this header on every call; without it the phone sign-in, the phone set-up code and every call with a phone
# pass are refused (code client_too_old), so the older page can neither sign in nor send. Raise the number whenever an older phone
# page must be shut out again.
PHONE_PAGE_HEADER, PHONE_PAGE_MARK = "HTTP_X_IMI_PHONE_PAGE", "2"
TOO_OLD = {"detail": "This phone page is out of date: open this page again with signal (it then loads the new page).",
           "code": "client_too_old"}


def phone_page_ok(request):
    return getattr(request, "META", {}).get(PHONE_PAGE_HEADER) == PHONE_PAGE_MARK


def token_hash(tok):
    return hashlib.sha256(tok.encode("utf-8")).hexdigest()


def new_phone_session(person, label):
    dev_tok, tok = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    now = timezone.now()
    dev = Device.objects.create(person=person, label=(label or "")[:100], token_hash=token_hash(dev_tok))
    LoginSession.objects.create(person=person, device=dev, token_hash=token_hash(tok),
                                expires_at=now + datetime.timedelta(days=PHONE_DAYS))
    return dev, tok


def client_address(request):
    """The caller's address. The front end on this same server passes calls on, so Django sees 127.0.0.1: only then is the
    X-Forwarded-For header believed, and its right-most address that is not this server is taken. From anywhere else the header is
    ignored (anyone can type it)."""
    meta = getattr(request, "META", {})
    remote = (meta.get("REMOTE_ADDR") or "").strip()
    if remote in LOOPBACK:
        import ipaddress
        for part in reversed((meta.get("HTTP_X_FORWARDED_FOR") or "").split(",")):
            part = part.strip()
            try:
                ipaddress.ip_address(part)
            except ValueError:
                continue
            if part not in LOOPBACK:
                return part
    return remote or None


def record_attempt(login_name, ok, request):
    LoginAttempt.objects.create(login_name=attempt_key(login_name), ok=ok, source=client_address(request))


def too_many_failures(login_name, request=None):
    """The 15-minute wait: 5 wrong tries for this login name, or 20 from this caller address (an address seen only as this server is
    never counted: it would be one wait for everybody)."""
    since = timezone.now() - FAIL_WINDOW
    if LoginAttempt.objects.filter(login_name=attempt_key(login_name), ok=False, at__gte=since).count() >= FAIL_LIMIT:
        return True
    src = client_address(request) if request is not None else None
    if src and src not in LOOPBACK:
        return LoginAttempt.objects.filter(source=src, ok=False, at__gte=since).count() >= ADDRESS_FAIL_LIMIT
    return False


def phone_pass_end(session_created_at, now):
    """30 days after the last use, but never later than 90 days after the sign-in."""
    return min(now + datetime.timedelta(days=PHONE_DAYS), session_created_at + datetime.timedelta(days=PHONE_MAX_DAYS))


def person_may_sign_in(person):
    """Both switches: the person (Person.active) and Django's own login (User.is_active)."""
    return person is not None and person.active and person.has_login and person.user.is_active


class BearerTokenAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        h = authentication.get_authorization_header(request).decode("latin-1")
        if not h.startswith("Bearer "):
            return None
        tok = h[7:].strip()
        if not tok or len(tok) > 200:
            raise exceptions.AuthenticationFailed("sign in again")
        if not phone_page_ok(request._request):             # fix batch 8 (P2-A): an older phone page sends nothing with a pass
            raise exceptions.AuthenticationFailed(TOO_OLD)
        now = timezone.now()
        s = (LoginSession.objects.select_related("person__user", "device")
             .filter(token_hash=token_hash(tok), revoked_at__isnull=True, expires_at__gt=now).first())
        if s is None or not person_may_sign_in(s.person) or (s.device is not None and s.device.revoked_at is not None):
            raise exceptions.AuthenticationFailed("sign in again")
        if now >= s.created_at + datetime.timedelta(days=PHONE_MAX_DAYS):     # S1: the outer limit, however often it is used
            raise exceptions.AuthenticationFailed("sign in again")
        if PHONE_PERMISSION not in permissions_of(s.person):         # D5: a phone token belongs to an inspector only
            raise exceptions.AuthenticationFailed("sign in again")
        if request.path.startswith(MANAGER_PREFIX):                  # D5: the manager routes take the web session only
            raise exceptions.PermissionDenied("the manager page is opened in the browser; a phone sign-in does not reach it")
        if (now - s.last_seen_at) > datetime.timedelta(minutes=5):       # sliding expiry, written at most every 5 minutes
            LoginSession.objects.filter(pk=s.pk).update(last_seen_at=now, expires_at=phone_pass_end(s.created_at, now))
        request._request.imi_device = s.device
        request._request.imi_session = s
        return (s.person.user, s)

    def authenticate_header(self, request):
        return 'Bearer realm="imi"'


class IdleTimeoutMiddleware:
    """Web sessions end after 30 idle minutes, and 8 hours after the sign-in whatever happens in between.

    The page's own timer calls (marked, see _is_page_timer_call) do not count as activity.

    SESSION_COOKIE_AGE alone is NOT the 8-hour cap: this middleware writes the session on every call, and each write
    moves Django's own end forward again. So the sign-in time is kept in the session (imi_login_at) and checked here."""

    def __init__(self, get_response):
        self.get_response = get_response

    @staticmethod
    def _is_page_timer_call(request):
        """D6: the manager page marks the calls its own 30-second timer makes (X-IMI-Auto-Refresh: 1, reads only). Those are
        not a person at the screen, so they leave the idle clock alone. A real click, or any write, still counts."""
        return request.method == "GET" and request.META.get("HTTP_X_IMI_AUTO_REFRESH") == "1"

    def __call__(self, request):
        if getattr(request, "user", None) is not None and request.user.is_authenticated and "imi_last_seen" in request.session:
            last = request.session.get("imi_last_seen")
            started = request.session.get("imi_login_at")
            now = timezone.now().timestamp()
            too_old = started is None or now - float(started) > settings.SESSION_COOKIE_AGE
            if too_old or (last is not None and now - float(last) > WEB_IDLE.total_seconds()):
                from django.contrib.auth import logout
                logout(request)
            elif not self._is_page_timer_call(request):
                request.session["imi_last_seen"] = now
        return self.get_response(request)


class ActivePersonSessionAuthentication(authentication.SessionAuthentication):
    """The office page's cookie session, refused at once (401, so the page shows its sign-in form) when the person is switched off."""

    def authenticate(self, request):
        got = super().authenticate(request)
        if got is None:
            return None
        person = getattr(got[0], "person", None)
        # the two on/off switches only: a person listed without a login (has_login false) holds no permission and keeps getting 403
        if person is not None and not (person.active and got[0].is_active):
            return None
        return got


def dev_signin_allowed():
    return getattr(settings, "IMI_ENV", "") == "development"
