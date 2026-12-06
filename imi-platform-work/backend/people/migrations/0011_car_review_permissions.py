"""Batch A part 1, item A8 (design addendum 11 v2.5, 2.3 steps 6, 11; D2 + Q1; Q4; Louis's second sheet, answers 1 and 2, 16 Nov 2026).
Older migrations are never edited.

'nc.review'        : the assistant regional manager, the regional manager, head office and the IMI manager (D2 + Q1).
'nc.close_no_reply': the regional manager, head office and the IMI manager (answer 2).
A CAR directed at FSA staff is reviewed or closed ONLY by the regional manager in scope or the IMI manager (answer 1): that rule is in
the database guard (ledger/0041), not in this role table. Never the raiser, never the recipient (database).
"""
from django.db import migrations

NEW = {"nc.review": ["arm", "rm", "ho", "imi_manager"], "nc.close_no_reply": ["rm", "ho", "imi_manager"]}


def add(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    for perm, roles in NEW.items():
        for role in roles:
            RolePermission.objects.get_or_create(role_id=role, permission=perm)


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=list(NEW)).delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0010_car_permissions")]
    operations = [migrations.RunPython(add, remove)]
