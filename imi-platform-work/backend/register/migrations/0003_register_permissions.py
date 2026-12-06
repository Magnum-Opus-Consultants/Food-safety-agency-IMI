"""Louis's office design (ROLES): who reads the abattoir register and who answers a CAR as the abattoir. Kept in this app's own migrations
so the people app's migration line is not touched. Older migrations are never edited.

- 'register.read' (read only): the abattoir register (Abattoirs tab, the shared route office/register/abattoirs). Every office role:
  head office, IMI manager, CEO, regional and assistant regional manager, PEO, NEO, industry and the vet. Each sees only its own scope
  (people.scope: national, its province, its abattoir). Not the inspector (his work is in the app) and not the caretaker.
- 'nc.industry_reply': the abattoir's own answer to a CAR directed at it. Role 'industry' ONLY; its scope is its own abattoir.
"""
from django.db import migrations

READERS = ["ho", "imi_manager", "ceo", "rm", "arm", "peo", "neo", "industry", "veterinarian"]
GRANTS = [(r, "register.read") for r in READERS] + [("industry", "nc.industry_reply")]


def add(apps, schema_editor):
    AppRole = apps.get_model("people", "AppRole")
    RolePermission = apps.get_model("people", "RolePermission")
    for role, perm in GRANTS:
        if AppRole.objects.filter(role_code=role).exists():
            RolePermission.objects.get_or_create(role_id=role, permission=perm)


def remove(apps, schema_editor):
    apps.get_model("people", "RolePermission").objects.filter(permission__in=["register.read", "nc.industry_reply"]).delete()


class Migration(migrations.Migration):
    dependencies = [("register", "0002_industry_reply_rules"), ("people", "0121_office_roles")]
    operations = [migrations.RunPython(add, remove)]
