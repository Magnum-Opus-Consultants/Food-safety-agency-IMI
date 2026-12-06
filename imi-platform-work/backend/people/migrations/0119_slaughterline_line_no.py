"""Production (spec "Production build spec (29 Nov 2026)"): every slaughter line gets its NUMBER at its abattoir (1-based), the order set-up
gives the lines in. A Production entry names its line by this number ("line": 1), so it must never change once given.

Existing lines are numbered per abattoir by their name read as a person reads it ("Line 2" before "Line 10"), then by their id; a new
line takes the next number (people.models.SlaughterLine.save). Required, unique per abattoir and from 1: people/0120 (its own
transaction, after the numbers are written)."""
import re

from django.db import migrations, models


def _natural(name):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name or "")]


def number_lines(apps, schema_editor):
    Line = apps.get_model("people", "SlaughterLine")
    by_abattoir = {}
    for ln in Line.objects.all():
        by_abattoir.setdefault(ln.abattoir_id, []).append(ln)
    for lines in by_abattoir.values():
        for n, ln in enumerate(sorted(lines, key=lambda x: (_natural(x.name), str(x.line_id))), start=1):
            Line.objects.filter(pk=ln.pk).update(line_no=n)


class Migration(migrations.Migration):
    dependencies = [("people", "0118_database_kind_rules")]
    operations = [
        migrations.AddField(model_name="slaughterline", name="line_no", field=models.PositiveSmallIntegerField(null=True)),
        migrations.RunPython(number_lines, migrations.RunPython.noop),
    ]
