"""Real sign-in S2 (design 19 Nov 2026, 2.9): the account history table. Its rules (append-only, the hash chain, the triggers that write
it) are in people/0114."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("people", "0112_ceo_role_and_accounts_manage")]
    operations = [
        migrations.CreateModel(
            name="AccountEvent",
            fields=[
                ("event_no", models.BigIntegerField(primary_key=True, serialize=False)),
                ("at", models.DateTimeField()),
                ("actor_id", models.UUIDField(blank=True, null=True)),
                ("actor_note", models.TextField(default="")),
                ("subject_id", models.UUIDField(blank=True, db_index=True, null=True)),
                ("kind", models.CharField(max_length=40)),
                ("detail", models.JSONField(default=dict)),
                ("reason", models.TextField(default="")),
                ("prev_hash", models.BinaryField()),
                ("row_hash", models.BinaryField()),
            ],
            options={"ordering": ["event_no"]},
        ),
    ]
