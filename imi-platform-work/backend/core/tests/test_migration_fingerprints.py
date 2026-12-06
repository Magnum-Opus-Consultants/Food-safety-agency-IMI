"""Django does not notice when an already-applied migration file is edited (note 04). This test does.

backend/migration-fingerprints.json holds the SHA-256 of every migration file. A changed file fails the test.
A new file must be added with:  sh scripts/run-django.sh migration_fingerprints --add-new
(that command never changes an existing fingerprint).
"""
import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from core.management.commands.migration_fingerprints import FINGERPRINTS, migration_files


class MigrationFingerprintTests(SimpleTestCase):
    def test_every_migration_file_has_a_fingerprint_and_none_changed(self):
        stored = json.loads(Path(FINGERPRINTS).read_text())
        files = migration_files()
        self.assertTrue(files, "no migration files found")
        for rel, path in files.items():
            self.assertIn(rel, stored, f"{rel} has no fingerprint: run migration_fingerprints --add-new")
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), stored[rel],
                             f"{rel} was EDITED after its fingerprint was taken: make a new migration instead")

    def test_no_fingerprint_for_a_missing_file(self):
        stored = json.loads(Path(FINGERPRINTS).read_text())
        files = migration_files()
        for rel in stored:
            self.assertIn(rel, files, f"{rel} has a fingerprint but the file is gone")

    def test_the_fingerprint_file_lives_in_the_repository(self):
        self.assertTrue(str(FINGERPRINTS).startswith(str(Path(settings.BASE_DIR))))
