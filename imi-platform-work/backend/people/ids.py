"""Login names, and the South African ID number some people will use as their login name (Louis, 19 Nov 2026: "let the person use
their id no as everybody knows his/hers").

The ID number is personal information (POPIA). It is held in ONE place only: the login-name field (Person.login_name and its copy in
Django's own auth_user.username, which is what Django's password check looks up). Everywhere else (screens, logs, the account history,
the slow-down counter) a login name that holds 6 or more digits ANYWHERE is shown only by its last 4 digits ("...1234"), and the
slow-down counter keeps only a keyed fingerprint of it (fix batch 7, P2-2, Fable 23 Nov 2026: before, only a RUN of 6 digits counted,
so "8001 0150 0908 7" was logged and stored as typed). A typed name that is not a login-name shape at all is never echoed: a log line
shows only its fingerprint (and last 4 digits), the counter only the fingerprint.

What the person types is normalised first (normalise_login): trimmed, small letters, and an all-digit name typed with spaces or
dashes loses them, so "8001 0150-0908 7" signs in as the ID number.

The ID number is never a password: the password is separate and secret (people.passwords refuses a password that holds the login name).
"""
import hashlib
import hmac
import re

from django.conf import settings

LOGIN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,149}")
SA_ID_RE = re.compile(r"\d{13}")
ID_SPACING = re.compile(r"[\s-]+")
NOT_DIGIT = re.compile(r"\D")          # any digit counts, ASCII or not (masking errs on the safe side)


def normalise_digits(login):
    """Trimmed; an all-digit name typed with spaces or dashes ("8001 0150-0908 7") becomes the digits alone. Anything else unchanged."""
    if not isinstance(login, str):
        return login
    s = login.strip()
    compact = ID_SPACING.sub("", s)
    if compact and compact.isascii() and compact.isdigit():
        return compact
    return s


def normalise_login(login):
    """What the sign-in doors look a typed login name up by (and count wrong tries against): normalise_digits, then small letters."""
    return normalise_digits(login or "").lower()


def _digits(login):
    return NOT_DIGIT.sub("", login or "")


def looks_like_id(login):
    """True when the name holds 6 or more digits anywhere (an ID number, or part of one, however typed): it is then masked everywhere."""
    return len(_digits(login)) >= 6


def fingerprint(login):
    """A keyed fingerprint (HMAC-SHA-256 with the program's secret key) of a normalised name: the same person typing his name another
    way gets the same fingerprint; nobody can turn it back into the name without the key."""
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), normalise_login(login)[:150].encode("utf-8"), hashlib.sha256).hexdigest()


def mask_login(login):
    """What a screen, a log line or the account history may show of a login name (or of what someone typed as one)."""
    login = login or ""
    if not login:
        return ""
    if not LOGIN_RE.fullmatch(login):             # not a login-name shape: never echoed, only its fingerprint (and last 4 digits)
        d = _digits(login)
        return "#" + fingerprint(login)[:12] + (f" (...{d[-4:]})" if len(d) >= 4 else "")
    if looks_like_id(login):
        return "..." + _digits(login)[-4:]
    return login


def sa_id_checksum_ok(number):
    """The 13th digit of a South African ID number is a Luhn check digit (from memory; see the agent report). A typing slip in one
    digit is then refused before the account is made."""
    if not SA_ID_RE.fullmatch(number or ""):
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def login_name_problem(login):
    """None if the login name may be used; else the reason in plain words (never echoing the name itself)."""
    if not isinstance(login, str) or not LOGIN_RE.fullmatch(login):
        return "a login name is 3 to 150 letters, digits, dots, dashes or underscores, starting with a letter or digit"
    if login.isdigit():
        if len(login) != 13:
            return "a login name made only of digits must be a 13-digit South African ID number"
        if not sa_id_checksum_ok(login):
            return "that ID number does not pass the ID number check (a digit may be mistyped)"
    return None


def attempt_key(login):
    """The key the slow-down counter (LoginAttempt.login_name) stores. A name that looks like an ID number (6 or more digits anywhere)
    or is not a login-name shape is stored only as its keyed fingerprint, so the counter table never holds an ID number or a typed
    name that may be one."""
    login = normalise_login(login)[:150]
    if LOGIN_RE.fullmatch(login) and not looks_like_id(login):
        return login
    return "#" + fingerprint(login)[:40]
