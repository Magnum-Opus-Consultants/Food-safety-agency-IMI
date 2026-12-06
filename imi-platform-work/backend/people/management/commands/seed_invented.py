"""Seed INVENTED set-up data for development: two abattoirs, their lines, and test people with roles.

Every name is made up and marked "(invented)". No real inspector, abattoir or person appears here.
Password (Louis's rule: never written in any file): taken from the environment variable IMI_SEED_PASSWORD typed into
the shell for this run only (at least 16 characters), or, if that is absent, made at random and printed ONCE on the
screen. It is never written to a file or a log by this tool. Running the tool twice changes nothing (existing rows are
left alone, including their passwords).
"""
import os
import secrets

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from people.dbkind import current_kind
from people.guards import NotInventedError, assert_all_invented
from people.models import Abattoir, Assignment, DatabaseKind, Person, SlaughterLine

PN, PS = "Invented Province North", "Invented Province South"

ABATTOIRS = [
    # code, name, province, tier, chillers, lines
    ("INV-A", "Abattoir A (invented)", PN, "medium", 2, [("Line 1", ["Cattle", "Sheep"])]),
    ("INV-B", "Abattoir B, pig line (invented)", PN, "high", 11, [("Line 1", ["Pigs (porkers)"])]),  # shaped like the pilot: 11 chillers
    ("INV-C", "Abattoir C (invented)", PS, "low", 2, [("Line 1", ["Cattle"])]),
]

PEOPLE = [
    # login, display, [(role, scope_type, scope_value)]
    ("insp1", "Inspector Test 1 (invented)", [("inspector", "abattoir", "INV-A")]),
    ("insp2", "Inspector Test 2 (invented)", [("inspector", "abattoir", "INV-A")]),
    ("insp3", "Inspector Test 3 (invented)", [("inspector", "abattoir", "INV-C")]),
    ("arm1", "Assistant Regional Manager Test (invented)", [("arm", "province", PN)]),
    ("rm1", "Regional Manager Test North (invented)", [("rm", "province", PN)]),
    ("rm2", "Regional Manager Test South (invented)", [("rm", "province", PS)]),
    ("imi1", "IMI Manager Test (invented)", [("imi_manager", "national", "")]),
    ("ho1", "Head Office Test (invented)", [("ho", "national", "")]),
    ("care1", "Caretaker Test (invented)", [("caretaker", "national", "")]),
    ("peo1", "PEO Test (invented)", [("peo", "province", PN)]),
    # Addendum 08 4.1 (Louis, 14 Nov 2026: "add 5 vets for the pilot"): 5 INVENTED vets for development, each at named abattoirs only.
    # Real vets come only at the pilot, with Louis's word before each release.
    ("vet1", "Vet Test 1 (invented)", [("veterinarian", "abattoir", "INV-A")]),
    ("vet2", "Vet Test 2 (invented)", [("veterinarian", "abattoir", "INV-A"), ("veterinarian", "abattoir", "INV-B")]),
    ("vet3", "Vet Test 3 (invented)", [("veterinarian", "abattoir", "INV-B")]),
    ("vet4", "Vet Test 4 (invented)", [("veterinarian", "abattoir", "INV-C")]),
    ("vet5", "Vet Test 5 (invented)", [("veterinarian", "abattoir", "INV-C")]),
]

MIN_TYPED = 16


class Command(BaseCommand):
    help = "Seed invented abattoirs and test people (development only)."

    def add_arguments(self, parser):
        parser.add_argument("--reset-passwords", action="store_true",
                            help="set the password of every INVENTED person to IMI_SEED_PASSWORD (required for this option)")

    def handle(self, *args, **opts):
        kind = current_kind()                       # real sign-in S5: never on a real database; marks an unmarked one 'invented'
        if kind == "real":
            raise CommandError("refusing: this database is marked real. Invented data never goes into it.")
        if kind is None:
            DatabaseKind.objects.create(id=1, kind="invented", set_by="seed_invented (made-up data only)")
        try:
            assert_all_invented()
        except NotInventedError as e:
            raise CommandError(str(e))
        typed = os.environ.get("IMI_SEED_PASSWORD")
        if typed is not None and len(typed) < MIN_TYPED:
            raise CommandError(f"IMI_SEED_PASSWORD must be at least {MIN_TYPED} characters")
        password = typed or secrets.token_urlsafe(18)
        if opts.get("reset_passwords"):
            if typed is None:
                raise CommandError("--reset-passwords needs IMI_SEED_PASSWORD typed for this run")
            n = 0
            for p in Person.objects.filter(is_invented=True).select_related("user"):
                p.user.set_password(typed)
                p.user.save(update_fields=["password"])
                n += 1
            self.stdout.write(f"Passwords reset for {n} invented people (the typed one; not shown).")
            return
        made_people = 0
        with transaction.atomic():
            for code, name, prov, tier, chillers, lines in ABATTOIRS:
                ab, _ = Abattoir.objects.get_or_create(code=code, defaults=dict(
                    name=name, species_group="red_meat", province=prov, tier=tier, chiller_count=chillers, is_invented=True))
                for ln, sp in lines:
                    SlaughterLine.objects.get_or_create(abattoir=ab, name=ln, defaults=dict(species=sp))
            for login, display, roles in PEOPLE:
                p = Person.objects.filter(login_name__iexact=login).first()
                if p is None:
                    p = Person.create_with_user(login, display, password=password, is_invented=True)
                    made_people += 1
                for role, st, sv in roles:
                    Assignment.objects.get_or_create(person=p, role_id=role, scope_type=st, scope_value=sv)
            assert_all_invented()
        self.stdout.write(f"Invented set-up data: {Abattoir.objects.count()} abattoirs, {Person.objects.count()} people "
                          f"({made_people} new).")
        if made_people and typed is None:
            self.stdout.write(f"Password for every invented person (shown once): {password}")
        elif made_people:
            self.stdout.write("Password: the one typed into IMI_SEED_PASSWORD for this run (not shown).")
        else:
            self.stdout.write("No new people; passwords unchanged.")
