"""Which sign-in door is open (design 2.2 and 2.11 point 4). Both doors check a password the same way; what differs is WHERE they open.

- "dev":      IMI_ENV=development, on a database of made-up (invented) people only.
- "password": IMI_ENV=pilot or production, on a database of real people only.
- None:       every other case (no IMI_ENV; development on real data; the pilot on made-up data): nobody signs in.
"""
from django.conf import settings

from .dbkind import current_kind, expected_kind
from .guards import NotInventedError, assert_all_invented

REAL_ENVS = ("pilot", "production")


def open_door():
    """(door, refusal text). door is "dev", "password" or None. Decided by the program's setting AND the database's own mark
    (S5, design 2.11): an unmarked database lets nobody in; a mark that disagrees with the setting lets nobody in."""
    env = getattr(settings, "IMI_ENV", "")
    kind = current_kind()
    if kind is None:
        return None, "Refused: this database is not marked real or made-up yet, so nobody signs in."
    if expected_kind() and expected_kind() != kind:
        return None, f"Refused: the program is set for {expected_kind()} data but this database is marked {kind}."
    if env == "development":
        if kind != "invented":
            return None, "Refused: development runs on invented data only."
        try:
            assert_all_invented()                   # a second lock (the database already refuses a real row here)
        except NotInventedError:
            return None, "Refused: development runs on invented data only."
        return "dev", ""
    if env in REAL_ENVS:
        if kind != "real":
            return None, "Refused: the pilot runs on real data only."
        return "password", ""
    return None, "Sign-in is switched off (IMI_ENV is not development, pilot or production)."


def person_fits_door(door, person):
    """A second lock: a made-up person only through the dev door, a real person only through the password door."""
    return person is not None and ((door == "dev" and person.is_invented) or (door == "password" and not person.is_invented))
