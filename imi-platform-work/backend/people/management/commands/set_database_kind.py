"""Mark this database ONCE as holding made-up or real people (real sign-in S5; design 2.11).

    manage.py set_database_kind real --operator "<full name>"        (the pilot database, the rehearsal database)
    manage.py set_database_kind invented --operator "<full name>"    (a new development copy; seed_invented does it by itself)

Refuses when the database is already marked (the mark is never changed), and when rows of the other kind are already in it.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from people.dbkind import current_kind
from people.models import Abattoir, DatabaseKind, Person


class Command(BaseCommand):
    help = "Mark this database once: real or invented (made-up)."

    def add_arguments(self, parser):
        parser.add_argument("kind", choices=["real", "invented"])
        parser.add_argument("--operator", default=None, help="full name of the person at the keyboard (asked for if left out)")

    def handle(self, *args, **o):
        operator = o["operator"] if o["operator"] is not None else input("Full name of the person at the keyboard: ")
        operator = " ".join((operator or "").split())
        if len(operator) < 3:
            raise CommandError("refused: type the FULL NAME of the person at the keyboard")
        have = current_kind()
        if have is not None:
            raise CommandError(f"refused: this database is already marked {have}. The mark is never changed.")
        other = o["kind"] == "real"
        if Person.objects.filter(is_invented=other).exists() or Abattoir.objects.filter(is_invented=other).exists():
            raise CommandError("refused: rows of the other kind are already in this database. Real and made-up data never meet.")
        with transaction.atomic():
            DatabaseKind.objects.create(id=1, kind=o["kind"], set_by=f"{operator} (set_database_kind)")
        self.stdout.write(f"This database is now marked {o['kind']}, for good.")
