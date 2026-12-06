"""Who may see and fill in evaluations (Louis's office design, ROLES and LOCK_TEXT: "Quarterly evaluations of FSA inspectors are FSA's
internal quality records (and personal information). Only FSA head office, the regional manager, the evaluator ... and the person see
them."). Older migrations are never edited.

- 'evaluation.read'  : ho, imi_manager, ceo (national), rm, arm (their provinces: people.scope).
- 'evaluation.write' : ho, imi_manager, rm, arm: fill in, sign and print an evaluation of a person in their scope. The CEO reads only (as
                       people/0112: the CEO decides nothing until Louis rules otherwise).
- NOT given to peo, neo, industry (the design hides the tab: "FSA's internal evaluations are not shown"), nor to veterinarian, inspector
  or caretaker: every evaluation route refuses them (403).
"""
from django.db import migrations

READ = ["ho", "imi_manager", "ceo", "rm", "arm"]
WRITE = ["ho", "imi_manager", "rm", "arm"]


def add(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    AppRole = apps.get_model("people", "AppRole")
    have = set(AppRole.objects.values_list("role_code", flat=True))
    for role in READ:
        if role in have:
            RolePermission.objects.get_or_create(role_id=role, permission="evaluation.read")
    for role in WRITE:
        if role in have:
            RolePermission.objects.get_or_create(role_id=role, permission="evaluation.write")


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=["evaluation.read", "evaluation.write"]).delete()


class Migration(migrations.Migration):
    dependencies = [("evaluations", "0003_form_definitions"), ("people", "0121_office_roles")]
    operations = [migrations.RunPython(add, remove)]
