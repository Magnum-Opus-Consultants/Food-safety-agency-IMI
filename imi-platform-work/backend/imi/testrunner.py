"""The test runner (real sign-in S5): the test database is MADE-UP data only, so it is marked 'invented' once it is built. Without a
mark the database takes no person or abattoir at all (people/0118). A test that needs a real-data database switches it inside its own
transaction (people.tests.kinds)."""
from django.db import connections
from django.test.runner import DiscoverRunner


class Runner(DiscoverRunner):
    def setup_databases(self, **kwargs):
        old = super().setup_databases(**kwargs)
        for alias in connections:
            with connections[alias].cursor() as cur:
                cur.execute("INSERT INTO people_databasekind (id, kind, set_at, set_by) SELECT 1, 'invented', now(), "
                            "'the test runner: made-up data only' WHERE NOT EXISTS (SELECT 1 FROM people_databasekind)")
        return old
