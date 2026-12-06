"""Password rules for real sign-in (design 2.4; Louis 19 Nov 2026: passwords first).

- At least 10 characters for inspectors and vets (they type it once per phone; the PIN does the daily work); at least 12 for anyone
  else (managers and above see a whole province or the country).
- Refused: one of Django's built-in list of common passwords, one made only of digits, one that holds the login name (so never the ID
  number), one that holds 6 or more digits in a row taken from the login name (part of the ID number), also when other signs stand
  between them ("80.01.01"; fix batch 7), one that holds a part of the
  person's own name, one too close to the login name (Django's similarity check).
- NOT required: capitals, digits or symbols. NOT forced: periodic changes. A sentence of words with spaces is welcome
  ("koei kalwe in die kraal").
Used through Django's validate_password (settings.AUTH_PASSWORD_VALIDATORS), with the auth user whose person carries the roles.
"""
import re

from django.core.exceptions import ValidationError

FIELD_ROLES = {"inspector", "veterinarian"}       # 10 characters; every other role (or none known): 12
FIELD_MIN, MANAGER_MIN = 10, 12


def _person(user):
    return getattr(user, "person", None) if user is not None else None


def minimum_length_for(person):
    from .scope import current_assignments
    if person is None:
        return MANAGER_MIN
    roles = set(current_assignments(person).values_list("role_id", flat=True))
    if not roles:                                   # a role given later (a start date ahead): count every assignment
        roles = set(person.assignments.values_list("role_id", flat=True))
    return FIELD_MIN if roles and roles <= FIELD_ROLES else MANAGER_MIN


class RoleMinimumLengthValidator:
    def validate(self, password, user=None):
        need = minimum_length_for(_person(user))
        if len(password) < need:
            raise ValidationError(f"The password is too short: at least {need} characters. A few words with spaces are fine.",
                                  code="password_too_short")

    def get_help_text(self):
        return f"At least {FIELD_MIN} characters for inspectors and vets, {MANAGER_MIN} for managers. A few words with spaces are fine."


class NotTheLoginOrNameValidator:
    """Never the login name (so never the ID number), never part of the ID number, never the person's own name."""

    def validate(self, password, user=None):
        p = _person(user)
        login = (p.login_name if p is not None else getattr(user, "username", "")) or ""
        flat = re.sub(r"\s+", "", password.lower())
        if login and login.lower() in flat:
            raise ValidationError("The password may not contain the login name (or the ID number).", code="password_has_login")
        # fix batch 7 (P3-2, Fable 23 Nov 2026): also with dots, dashes or other signs between the digits ("80.01.01 koei"): the
        # password's digits alone are checked too, against every 6 digits in a row of the login name's digits
        login_digits, pw_digits = re.sub(r"\D", "", login), re.sub(r"\D", "", password)
        if len(login_digits) >= 6:
            for i in range(len(login_digits) - 5):
                part = login_digits[i:i + 6]
                if part in flat or part in pw_digits:
                    raise ValidationError("The password may not contain part of the ID number.", code="password_has_id_part")
        names = re.split(r"[^a-z]+", (p.display_name if p is not None else "").lower())
        for part in names:
            if len(part) >= 4 and part not in ("invented", "practice") and part in flat:
                raise ValidationError("The password may not contain your own name.", code="password_has_name")

    def get_help_text(self):
        return "Not your login name, not your ID number, not your own name."
