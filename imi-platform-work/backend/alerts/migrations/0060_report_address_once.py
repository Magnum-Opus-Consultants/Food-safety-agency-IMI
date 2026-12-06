"""Fable review 17 Nov 2026, P2-3: a slip in the Morning report mail list never refuses a Morning close, a second signature or the
approval of a correction. Older migrations are never edited.

1. Existing duplicates (the same ACTIVE address, case and spaces ignored) are kept, never deleted: the oldest row stays active, the
   others are marked inactive.
2. An address is active on the list only once (unique rule `report_recipient_address_once`).
3. `imi_queue_report` (alerts/0011) is replaced by the same insert with ON CONFLICT DO NOTHING on the one-mail-per-cause-and-address
   rule, so even a duplicate that reaches the list some other way makes one mail, never a refused close.
"""
from django.db import migrations, models
from django.db.models import Q
from django.db.models.functions import Lower, Trim

SQL = r"""
CREATE OR REPLACE FUNCTION imi_queue_report(rec uuid, k text, ctable text, cid uuid) RETURNS void LANGUAGE sql AS $$
  INSERT INTO alerts_morningreportmail (record_id, kind, cause_table, cause_id, recipient_label, recipient_address, state, attempts,
                                        next_attempt_at, created_at)
  SELECT rec, k, ctable, cid, r.label, r.address, 'queued', 0, now(), now() FROM alerts_reportrecipient r WHERE r.active
  ORDER BY r.id
  ON CONFLICT ON CONSTRAINT report_mail_one_per_cause_and_address DO NOTHING $$;
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION imi_queue_report(rec uuid, k text, ctable text, cid uuid) RETURNS void LANGUAGE sql AS $$
  INSERT INTO alerts_morningreportmail (record_id, kind, cause_table, cause_id, recipient_label, recipient_address, state, attempts,
                                        next_attempt_at, created_at)
  SELECT rec, k, ctable, cid, r.label, r.address, 'queued', 0, now(), now() FROM alerts_reportrecipient r WHERE r.active $$;
"""


def one_active_per_address(apps, schema_editor):
    """Keep the oldest active row per address (lowest id); mark the later active copies inactive. Nothing is deleted."""
    R = apps.get_model("alerts", "ReportRecipient")
    seen = set()
    for r in R.objects.filter(active=True).order_by("id"):
        key = r.address.strip().lower()
        if key in seen:
            R.objects.filter(pk=r.pk).update(active=False)
        else:
            seen.add(key)


class Migration(migrations.Migration):
    dependencies = [("alerts", "0011_morning_report_triggers")]
    operations = [
        migrations.RunPython(one_active_per_address, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="reportrecipient",
            constraint=models.UniqueConstraint(Lower(Trim("address")), condition=Q(active=True), name="report_recipient_address_once"),
        ),
        migrations.RunSQL(SQL, REVERSE),
    ]
