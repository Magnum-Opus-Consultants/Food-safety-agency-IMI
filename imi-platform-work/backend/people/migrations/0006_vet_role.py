"""The vet role's foundation (design addendum 08 section 4.2, R27; Louis 14 Nov 2026). Older migrations are never edited.

Role 'veterinarian' with READ rights only, in its own abattoirs: setup.read, form.read, record.read, alert.read. NOT sync.morning
(the Morning decision is the inspector's), not ledger.read, not correction.decide, conflict.settle, alert.ack or site.settings.write.
The vet's own decision on a detained carcass (vet.decide, vet.confirm, vet.line_stop) is slice 2 and NOT granted here."""
from django.db import migrations

VET_PERMS = ["setup.read", "form.read", "record.read", "alert.read"]


def add(apps, schema_editor):
    AppRole = apps.get_model("people", "AppRole")
    RolePermission = apps.get_model("people", "RolePermission")
    AppRole.objects.get_or_create(role_code="veterinarian", defaults={"label": "Veterinarian"})
    for perm in VET_PERMS:
        RolePermission.objects.get_or_create(role_id="veterinarian", permission=perm)


class Migration(migrations.Migration):
    dependencies = [("people", "0005_site_setting_rules")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
