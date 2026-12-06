"""Copy a version to a new DRAFT (step 1 of a swap, design 2.3). The copy is never used until it is published."""
import hashlib
import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max

from formdefs.models import FormItem, FormVersion


class Command(BaseCommand):
    help = "form_copy <form_code> <version_no>"

    def add_arguments(self, parser):
        parser.add_argument("form_code")
        parser.add_argument("version_no", type=int)

    def handle(self, *args, **o):
        src = FormVersion.objects.filter(form_id=o["form_code"], version_no=o["version_no"]).first()
        if src is None:
            raise CommandError("no such version")
        with transaction.atomic():
            n = FormVersion.objects.filter(form_id=src.form_id).aggregate(m=Max("version_no"))["m"] + 1
            v = FormVersion.objects.create(form_id=src.form_id, version_no=n, state="draft", placeholder=src.placeholder,
                                           source_document=f"DRAFT copy of version {src.version_no}: {src.source_document}",
                                           content_hash=hashlib.sha256(f"copy:{uuid.uuid4()}".encode()).hexdigest())
            for it in src.items.all():
                it.pk = None
                it.form_item_id = uuid.uuid4()
                it.form_version = v
                it.save(force_insert=True)
        self.stdout.write(f"{v.form_id} version {v.version_no}: draft copy of version {src.version_no}")
