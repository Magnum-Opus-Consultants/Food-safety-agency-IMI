"""Real sign-in S5 (design 19 Nov 2026, 2.11): the database's own mark, 'invented' or 'real'. Rules in people/0118."""
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("people", "0116_setup_code_rules")]
    operations = [
        migrations.CreateModel(
            name="DatabaseKind",
            fields=[
                ("id", models.SmallIntegerField(default=1, primary_key=True, serialize=False)),
                ("kind", models.CharField(max_length=16)),
                ("set_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("set_by", models.TextField()),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("id", 1)), name="database_kind_one_row"),
                    models.CheckConstraint(condition=models.Q(("kind__in", ["invented", "real"])), name="database_kind_values"),
                ],
            },
        ),
    ]
