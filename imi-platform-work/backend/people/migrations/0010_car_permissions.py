"""Batch A part 1, item A6 (design addendum 11 v2.5, 2.6; Louis Q3, confirmed 16 Nov 2026). Older migrations are never edited.

'nc.withdraw'   : the regional manager and the IMI manager (never the ARM, never head office; Q3).
'nc.due_change' : the assistant regional manager and the regional manager (2.3 step 7), after the issue.
The inspector's own due date change before the issue rides on 'sync.morning'. No other role gets these permissions.
"""
from django.db import migrations

NEW = {"nc.withdraw": ["rm", "imi_manager"], "nc.due_change": ["arm", "rm"]}


def add(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    for perm, roles in NEW.items():
        for role in roles:
            RolePermission.objects.get_or_create(role_id=role, permission=perm)


def remove(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    RolePermission.objects.filter(permission__in=list(NEW)).delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0009_vet_decide_and_confirm")]
    operations = [migrations.RunPython(add, remove)]
