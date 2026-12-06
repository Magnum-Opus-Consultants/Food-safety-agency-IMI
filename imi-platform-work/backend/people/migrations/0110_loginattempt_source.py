"""Real sign-in S1 (design 19 Nov 2026, 2.6): the caller's address on every sign-in try, for the wait per caller address."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("people", "0100_merge_a9_and_a14")]
    operations = [
        migrations.AddField(model_name="loginattempt", name="source",
                            field=models.GenericIPAddressField(blank=True, db_index=True, null=True)),
    ]
