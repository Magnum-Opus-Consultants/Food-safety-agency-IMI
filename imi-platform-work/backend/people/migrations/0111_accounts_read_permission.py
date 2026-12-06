"""Real sign-in S1 (design 19 Nov 2026, 2.6 and 2.8): 'accounts.read', to see the people in one's own area and the warning line after
many wrong sign-in tries. Regional manager, assistant regional manager, IMI manager and head office. Older migrations are never edited."""
from django.db import migrations

NEW = {"accounts.read": ["arm", "rm", "imi_manager", "ho"]}


def add(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    for perm, roles in NEW.items():
        for role in roles:
            RolePermission.objects.get_or_create(role_id=role, permission=perm)


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=list(NEW)).delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0110_loginattempt_source")]
    operations = [migrations.RunPython(add, remove)]
