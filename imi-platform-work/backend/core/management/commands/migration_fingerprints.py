"""Fingerprints (SHA-256) of every migration file, so an edited, already-applied migration is caught (note 04).

  migration_fingerprints            show which files are new or changed (changes nothing)
  migration_fingerprints --add-new  add fingerprints for NEW files only; an existing fingerprint is never changed
"""
import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

FINGERPRINTS = Path(settings.BASE_DIR) / "migration-fingerprints.json"


def migration_files():
    base = Path(settings.BASE_DIR)
    out = {}
    for p in sorted(base.glob("*/migrations/[0-9]*.py")):
        out[str(p.relative_to(base))] = p
    return out


class Command(BaseCommand):
    help = "Check or add migration file fingerprints."

    def add_arguments(self, parser):
        parser.add_argument("--add-new", action="store_true")

    def handle(self, *args, **opts):
        stored = json.loads(FINGERPRINTS.read_text()) if FINGERPRINTS.exists() else {}
        changed, new = [], []
        for rel, path in migration_files().items():
            h = hashlib.sha256(path.read_bytes()).hexdigest()
            if rel not in stored:
                new.append(rel)
                if opts["add_new"]:
                    stored[rel] = h
            elif stored[rel] != h:
                changed.append(rel)
        if changed:
            raise CommandError("EDITED migration file(s), make a new migration instead: " + ", ".join(changed))
        if opts["add_new"]:
            FINGERPRINTS.write_text(json.dumps(dict(sorted(stored.items())), indent=1) + "\n")
        self.stdout.write(f"{len(new)} new file(s){' added' if opts['add_new'] else ''}: {', '.join(new) or '-'}")
