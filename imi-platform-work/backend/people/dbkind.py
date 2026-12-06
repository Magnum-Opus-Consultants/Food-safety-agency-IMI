"""The database's own mark, 'invented' or 'real' (real sign-in S5; design 2.11), and the start-up check.

The program REFUSES TO START when what it is told (IMI_DB_KIND, or IMI_ENV: development = invented, pilot or production = real) and the
database's mark disagree, and when it is told 'real' but the database has no mark. The check runs once when the web program loads its
middleware (runserver, the WSGI server), before it answers anybody.
"""
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, MiddlewareNotUsed
from django.db import DatabaseError, connection

ENV_KIND = {"development": "invented", "pilot": "real", "production": "real"}


def current_kind():
    """'invented', 'real', or None (not marked yet, or the table does not exist yet)."""
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT to_regclass('people_databasekind') IS NOT NULL")
            if not cur.fetchone()[0]:
                return None
            cur.execute("SELECT kind FROM people_databasekind WHERE id = 1")
            row = cur.fetchone()
            return row[0] if row else None
    except DatabaseError:
        return None


def expected_kind():
    return getattr(settings, "IMI_DB_KIND", "") or ENV_KIND.get(getattr(settings, "IMI_ENV", ""))


def check_database_kind():
    """Raise ImproperlyConfigured when the program must not start on this database."""
    want = expected_kind()
    if not want:
        return
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
    except DatabaseError:
        return                                  # the database cannot be reached: the health check says so; sign-in stays shut
    have = current_kind()
    if have is None and want == "real":
        raise ImproperlyConfigured("refusing to start: this database has no mark. A real database is marked first "
                                   "(manage.py set_database_kind real --operator \"...\").")
    if have is not None and have != want:
        raise ImproperlyConfigured(f"refusing to start: the program is set for {want} data (IMI_ENV={getattr(settings, 'IMI_ENV', '')!r}, "
                                   f"IMI_DB_KIND={getattr(settings, 'IMI_DB_KIND', '')!r}) but database "
                                   f"{settings.DATABASES['default']['NAME']} is marked {have}. Real and made-up data never meet.")


class DatabaseKindStartupCheck:
    """First in MIDDLEWARE: runs the check once when the program loads; then steps out of the way (MiddlewareNotUsed)."""

    def __init__(self, get_response):
        check_database_kind()
        raise MiddlewareNotUsed("database kind checked at start-up")
