"""Louis's office design, National morning view, "Inspection staff: who completed the daily record" (Louis, 7 Nov 2026). Older
migrations are never edited.

The three views (morning, daily records, Schedule 8 and 9) need only 'record.read', which every office role already holds, scoped to its
abattoirs. The staff card names FSA's inspectors and their missed days: FSA's internal follow-up, shown only where the design shows it
(head office and the regional manager; never the PEO, the NEO or industry, as the evaluations):
- 'staff.daily.read': see who completed the daily record and who did not (ho, imi_manager, ceo, rm, arm);
- 'staff.daily.act' : record the regional manager's action on a missed day (ho, imi_manager, rm, arm). The CEO reads only.
"""
from django.db import migrations

READ = ["ho", "imi_manager", "ceo", "rm", "arm"]
ACT = ["ho", "imi_manager", "rm", "arm"]


def add(apps, schema_editor):
    RolePermission = apps.get_model("people", "RolePermission")
    AppRole = apps.get_model("people", "AppRole")
    have = set(AppRole.objects.values_list("role_code", flat=True))
    for role in READ:
        if role in have:
            RolePermission.objects.get_or_create(role_id=role, permission="staff.daily.read")
    for role in ACT:
        if role in have:
            RolePermission.objects.get_or_create(role_id=role, permission="staff.daily.act")


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=["staff.daily.read", "staff.daily.act"]).delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0121_office_roles"), ("officeviews", "0001_initial")]
    operations = [migrations.RunPython(add, remove)]
