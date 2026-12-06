"""Real sign-in S3 (design 19 Nov 2026, 2.5): the one-time set-up codes (only their hash). Rules in people/0116."""
import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("people", "0114_account_history_rules")]
    operations = [
        migrations.CreateModel(
            name="SetupCode",
            fields=[
                ("code_id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("code_hash", models.CharField(max_length=200)),
                ("issued_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("expires_at", models.DateTimeField()),
                ("used_at", models.DateTimeField(blank=True, null=True)),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("issued_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                                to="people.person")),
                ("person", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="setup_codes", to="people.person")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(condition=models.Q(("cancelled_at__isnull", True), ("used_at__isnull", True)),
                                            fields=("person",), name="setup_code_one_live_per_person"),
                    models.CheckConstraint(condition=models.Q(("issued_by", models.F("person")), _negated=True),
                                           name="setup_code_not_for_oneself"),
                    models.CheckConstraint(condition=models.Q(("used_at__isnull", True), ("cancelled_at__isnull", True), _connector="OR"),
                                           name="setup_code_used_or_cancelled"),
                ],
            },
        ),
    ]
