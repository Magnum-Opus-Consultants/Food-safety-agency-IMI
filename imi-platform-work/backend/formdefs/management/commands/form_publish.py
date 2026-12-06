"""Publish a draft version. Days already open stay on their version; new days open on this one."""
import datetime

from django.core.management.base import BaseCommand, CommandError

from formdefs.loader import publish
from formdefs.models import FormVersion


class Command(BaseCommand):
    help = "form_publish <form_code> <version_no> [--signed-off-by NAME --signed-off-on YYYY-MM-DD]"

    def add_arguments(self, parser):
        parser.add_argument("form_code")
        parser.add_argument("version_no", type=int)
        parser.add_argument("--signed-off-by", default=None)
        parser.add_argument("--signed-off-on", default=None)

    def handle(self, *args, **o):
        v = FormVersion.objects.filter(form_id=o["form_code"], version_no=o["version_no"]).first()
        if v is None:
            raise CommandError("no such version")
        on = datetime.date.fromisoformat(o["signed_off_on"]) if o["signed_off_on"] else None
        try:
            publish(v, signed_off_by=o["signed_off_by"], signed_off_on=on)
        except ValueError as e:
            raise CommandError(str(e))
        self.stdout.write(f"{v.form_id} version {v.version_no}: published")
