"""Louis, 14 Nov 2026 (clarifying who sets the number of sterilizer and hand-wash readings): "is developed in line with facilities own
internal controls, FSA is appointed for regulatory control and will conform to procedures and guides - if there are deviations the
frequency of the inspections can increase". Every site reading number therefore carries its SOURCE: the facility's own document
reference (for example its quality management system procedure number and version).

- New column people_siteitemsetting.source_document. Lines written before this migration keep an empty source (they cannot be changed:
  the table is append-only); the CHECK is added NOT VALID so it binds every NEW line and leaves the old ones as they were written.
- The append-only triggers of 0005 are untouched: a source is never edited afterwards; a new line is written instead.
Older migrations are never edited. NOT REVERSIBLE on purpose (reverse_sql=None)."""
from django.db import migrations, models

SQL = r"""
ALTER TABLE people_siteitemsetting ADD CONSTRAINT site_setting_source_required CHECK (length(btrim(source_document)) > 0) NOT VALID;
"""


class Migration(migrations.Migration):
    dependencies = [("people", "0007_person_has_login_and_vet_scope")]
    operations = [
        migrations.AddField(model_name="siteitemsetting", name="source_document", field=models.CharField(default="", max_length=300)),
        migrations.RunSQL(SQL, reverse_sql=None),
    ]
