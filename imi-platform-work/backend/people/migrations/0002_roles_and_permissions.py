"""The slice 1 role and permission table (design 03, section 6). Everything not listed is denied.

A starting point, not decided by Louis (design 11: "the role permission table (a starting point, not decided)").
"""
from django.db import migrations

ROLES = [
    ("inspector", "Inspector"),
    ("arm", "Assistant regional manager"),
    ("rm", "Regional manager"),
    ("imi_manager", "IMI manager"),
    ("ho", "Head office"),
    ("caretaker", "Caretaker (system health only)"),
    ("peo", "PEO (no access in slice 1)"),
    ("neo", "NEO (no access in slice 1)"),
    ("industry", "Industry (no access in slice 1)"),
    ("abattoir_manager", "Abattoir manager (no access in slice 1)"),
]

READ_IN_SCOPE = ["setup.read", "form.read", "record.read", "ledger.read", "alert.read"]
PERMS = {
    "inspector": ["setup.read", "form.read", "sync.morning", "record.read.own"],
    "arm": READ_IN_SCOPE + ["correction.decide"],
    "rm": READ_IN_SCOPE + ["correction.decide", "alert.ack", "conflict.settle"],
    "imi_manager": READ_IN_SCOPE + ["correction.decide", "alert.ack"],
    "ho": READ_IN_SCOPE + ["correction.decide", "alert.ack"],
    "caretaker": ["health.read"],
}


def add(apps, schema_editor):
    AppRole = apps.get_model("people", "AppRole")
    RolePermission = apps.get_model("people", "RolePermission")
    for code, label in ROLES:
        AppRole.objects.create(role_code=code, label=label)
    for code, perms in PERMS.items():
        for perm in perms:
            RolePermission.objects.create(role_id=code, permission=perm)


class Migration(migrations.Migration):
    dependencies = [("people", "0001_initial")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
