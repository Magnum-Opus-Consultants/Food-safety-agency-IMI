"""Load a form version from its data file as a DRAFT (it is never edited after publishing)."""
from django.core.management.base import BaseCommand, CommandError

from formdefs.loader import load_form_file, publish


class Command(BaseCommand):
    help = "form_load <data file> [--publish] [--signed-off-by NAME]"

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--publish", action="store_true")
        parser.add_argument("--signed-off-by", default=None)

    def handle(self, *args, **o):
        try:
            v = load_form_file(o["path"])
            if o["publish"] and v.state == "draft":
                publish(v, signed_off_by=o["signed_off_by"])
        except ValueError as e:
            raise CommandError(str(e))
        self.stdout.write(f"{v.form_id} version {v.version_no}: {v.state}{' (PLACEHOLDER content)' if v.placeholder else ''}, {v.items.count()} items")
