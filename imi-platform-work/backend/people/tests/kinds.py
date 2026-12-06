"""Test helpers (real sign-in S5). Each change happens inside the test's own transaction and is rolled back with it."""
import contextlib

from django.db import connection


def _sql(*statements):
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")          # no pending deferred checks may block the ALTER TABLE below
        for s in statements:
            cur.execute(s)


def mark_database(kind):
    """Make the test database 'real' or 'invented' (or None: unmarked), as if it had been marked so."""
    _sql("ALTER TABLE people_databasekind DISABLE TRIGGER USER", "DELETE FROM people_databasekind",
         *( [f"INSERT INTO people_databasekind (id, kind, set_at, set_by) VALUES (1, '{kind}', now(), 'test')"] if kind else []),
         "ALTER TABLE people_databasekind ENABLE TRIGGER USER")


@contextlib.contextmanager
def wrong_kind_allowed():
    """Force a row of the wrong kind in (the database trigger switched off for the block), to prove the program's second lock."""
    _sql("ALTER TABLE people_person DISABLE TRIGGER kind_check", "ALTER TABLE people_abattoir DISABLE TRIGGER kind_check")
    try:
        yield
    finally:
        _sql("ALTER TABLE people_person ENABLE TRIGGER kind_check", "ALTER TABLE people_abattoir ENABLE TRIGGER kind_check")
