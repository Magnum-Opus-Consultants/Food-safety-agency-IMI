"""Batch A part 2 integration (18 Nov 2026): joins the two alerts branches of the migration graph. No operation.

- alerts/0020-0022 (A11, A12): `imi_make_alert` delivers through `imi_queue_deliveries` (province filter); the day-3 alert tables and the
  alert_type CHECK with every type (A12 adds car_overdue_day3, car_not_issued_day3; no other branch adds an alert type).
- alerts/0060 (Fable fix P2-3): `imi_queue_report` with ON CONFLICT DO NOTHING and the one-active-address rule of the report mail list.
The two lines replace DIFFERENT functions (imi_make_alert / imi_queue_report), so the order between them does not matter and nothing has
to be re-created here.
"""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("alerts", "0022_day3_alert_rules"), ("alerts", "0060_report_address_once")]
    operations = []
