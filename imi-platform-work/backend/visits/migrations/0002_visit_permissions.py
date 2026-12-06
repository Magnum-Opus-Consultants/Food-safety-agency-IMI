"""Who may see and do what on 'My visits' (Louis's design: "My visits and the on-duty card are the working tools of FSA head office
and the regional managers"; the PEO, the NEO and industry do not see the tab). Older migrations are never edited.

- visits.read: head office, IMI manager, CEO, regional manager, assistant regional manager.
- visits.write: head office, IMI manager, regional manager, assistant regional manager (start, answer, sign and submit a visit, remove a
  suggested stop, raise a staffing finding). The CEO reads only (people/0112's assumption).
- visits.approve: head office, IMI manager, regional manager ("the assistant regional manager may submit a visit alone; only the
  regional manager approves a change afterwards", Louis 8 Nov 2026).
"""
from django.db import migrations

GRANTS = [("visits.read", ["ho", "imi_manager", "ceo", "rm", "arm"]),
          ("visits.write", ["ho", "imi_manager", "rm", "arm"]),
          ("visits.approve", ["ho", "imi_manager", "rm"])]


def add(apps, schema_editor):
    AppRole = apps.get_model("people", "AppRole")
    RolePermission = apps.get_model("people", "RolePermission")
    have = set(AppRole.objects.values_list("role_code", flat=True))
    for perm, roles in GRANTS:
        for role in roles:
            if role in have:
                RolePermission.objects.get_or_create(role_id=role, permission=perm)


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=[p for p, _ in GRANTS]).delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0121_office_roles"), ("visits", "0001_initial")]
    operations = [migrations.RunPython(add, remove)]
