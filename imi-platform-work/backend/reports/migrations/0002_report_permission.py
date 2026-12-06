"""Reporting (Louis Visagie, 28 Nov 2026): the permission 'report.read', to see the reports and save them as PDF, Excel and Word. Each
report is limited to the person's own scope for this permission: the regional manager and the assistant regional manager their
province, the IMI manager, head office and the CEO the country, a vet his own abattoirs. Not the inspector (his work is on the phone),
not the caretaker. Kept in this app's own migrations so the people app's migration line is not touched. Older migrations are never edited."""
from django.db import migrations

ROLES = ["arm", "rm", "imi_manager", "ho", "ceo", "veterinarian"]


def add(apps, schema_editor):
    AppRole = apps.get_model("people", "AppRole")
    RolePermission = apps.get_model("people", "RolePermission")
    for role in ROLES:
        if AppRole.objects.filter(role_code=role).exists():
            RolePermission.objects.get_or_create(role_id=role, permission="report.read")


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission="report.read").delete()


class Migration(migrations.Migration):
    dependencies = [("reports", "0001_initial"), ("people", "0118_database_kind_rules")]
    operations = [migrations.RunPython(add, remove)]
