"""Vet slice 2 (design addendum 08 section 4.2; R29; Louis 14 Nov 2026: vets get their own logins). Older migrations are never edited.

The role 'veterinarian' now also carries 'vet.decide' (the vet's own decision on a detained carcass, with a finger signature) and
'vet.confirm' (confirm an entry an inspector made for that vet). Still NOT: 'vet.line_stop' (TO BE CONFIRMED in the addendum, not part
of R28 to R30), 'sync.morning', 'ledger.read' or any manager action. No other role gets these two permissions."""
from django.db import migrations

NEW_PERMS = ["vet.decide", "vet.confirm"]


def add(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    for perm in NEW_PERMS:
        RolePermission.objects.get_or_create(role_id="veterinarian", permission=perm)


class Migration(migrations.Migration):
    dependencies = [("people", "0008_site_setting_source_document")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
