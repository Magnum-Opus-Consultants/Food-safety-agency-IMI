"""Production (spec 29 Nov 2026): a slaughter line's number is required, unique per abattoir and from 1 (numbers written by people/0119)."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("people", "0119_slaughterline_line_no")]
    operations = [
        migrations.AlterField(model_name="slaughterline", name="line_no", field=models.PositiveSmallIntegerField()),
        migrations.AddConstraint(model_name="slaughterline",
                                 constraint=models.UniqueConstraint(fields=["abattoir", "line_no"], name="line_unique_no_per_abattoir")),
        migrations.AddConstraint(model_name="slaughterline",
                                 constraint=models.CheckConstraint(condition=models.Q(line_no__gte=1), name="line_no_from_1")),
    ]
