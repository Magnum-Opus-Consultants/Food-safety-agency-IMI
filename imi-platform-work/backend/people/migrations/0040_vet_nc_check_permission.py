"""Batch A part 2, item A14 (design addendum 11 v2.6, 2.3 step 5, 2.6; D3, P2-1). Older migrations are never edited.

'vet.nc_check': the vet's check of a CAR's fix on site, on the vet's page. Role 'veterinarian' only (deny by default). The scope (the
vet's own abattoirs), the login (`has_login`) and "never the FSA-staff recipient" are checked by the program and the database
(ledger/0071).
"""
from django.db import migrations

NEW = {"vet.nc_check": ["veterinarian"]}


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
