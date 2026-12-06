"""Load the made-up notes of "Your input" from Louis's design (renderInput's NOTES, IMI website mock-up, 6 Nov 2026), word for word,
with the design's own dates and names ("Head office (demo)", ...). Their attached files are the design's example names only: no file
content exists, so they are shown as names (no download).

Safe to run twice (each note is loaded once). Refuses a database that is not marked 'invented' (made-up data never goes into a real
database). The fixed texts (Compliance, Report layouts, Questions) are not made-up data: migration 0004 loads them into every database.
"""
import datetime
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from officecontent.models import Note, NoteFile
from people.dbkind import current_kind

SA = ZoneInfo("Africa/Johannesburg")

NOTES = [
    ("design-note-1", "Reports and deadlines", "Provincial reports are due by the 7th; the national pack by the 10th (demo note).",
     "Head office (demo)", (2026, 11, 2, 16, 10), []),
    ("design-note-2", "PEOs and provinces", "Free State PEO asks for the staffing table with every monthly pack (demo note).",
     "Regional manager (demo)", (2026, 10, 30, 9, 25), ["PEO letter scan (demo).pdf"]),
    ("design-note-3", "Non-conformance types", "Add 'water supply' as its own category on the phone list? (demo note)",
     "Head office (demo)", (2026, 10, 29, 14, 2), ["chiller photo (demo).jpg"]),
    ("design-note-4", "Inspectors and structure", "Relief inspector cover for December leave to be planned per region (demo note).",
     "Head office (demo)", (2026, 10, 28, 11, 40), []),
]


class Command(BaseCommand):
    help = "Load the made-up notes of the office tab 'Your input' (Louis's design). Made-up databases only; safe to run twice."

    def handle(self, *args, **opts):
        kind = current_kind()
        if kind != "invented":
            raise CommandError(f"refusing: this database is marked {kind or 'nothing yet'}, not 'invented'. Made-up notes go only "
                               "into a made-up database.")
        made = 0
        with transaction.atomic():
            for key, topic, text, who, at, files in NOTES:
                if Note.objects.filter(seed_key=key).exists():
                    continue
                when = datetime.datetime(*at, tzinfo=SA)
                note = Note.objects.create(topic=topic, text=text, author=None, author_label=who, created_at=when, seed_key=key)
                for i, name in enumerate(files):
                    NoteFile.objects.create(note=note, name=name, content=None, size=0, added_at=when, position=i)
                made += 1
        self.stdout.write(f"Your input: {made} made-up note(s) loaded, {len(NOTES) - made} already there.")
