"""Batch A part 2, item A9 (design addendum 11 v2.6, 2.3 step 8, 2.6; D4, D5; Louis Q2). Older migrations are never edited.

'nc.correct_24h': the REGIONAL MANAGER only (2.6: "nc.correct_24h (RM)"). The assistant regional manager, head office, the IMI manager and
the inspector do not hold it. Scope, login, "never the raiser" and "never the FSA-staff recipient" are in the database guard
(ledger/0061), not in this role table.
"""
from django.db import migrations

NEW = {"nc.correct_24h": ["rm"]}


def add(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    for perm, roles in NEW.items():
        for role in roles:
            RolePermission.objects.get_or_create(role_id=role, permission=perm)


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=list(NEW)).delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0011_car_review_permissions")]
    operations = [migrations.RunPython(add, remove)]
