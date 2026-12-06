"""Batch A part 2 integration (18 Nov 2026): joins two ledger branches of the migration graph. No operation.

- ledger/0060-0061 (A9): the regional manager's 24-hour correction; 0061 REPLACES imi_guard_nc_review so the check-on-site rule reads the
  CORRECTED level (imi_car_level).
- ledger/0090-0093 (Fable fixes P2-2, P3-2, P3-3, P3-4): each adds its OWN trigger function (imi_guard_nc_issue_staff,
  imi_guard_nc_review_returned, imi_guard_nc_check_issued, imi_guard_nc_due_change_closed); none replaces a function of 0041 or 0061.
So the order between the two lines does not matter here. (The A14 line, ledger/0070-0071, ALSO replaces imi_guard_nc_review: that join
is ledger/0101 + 0102.)
"""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("ledger", "0061_nc_wording_correction_rules"), ("ledger", "0093_no_due_change_on_a_closed_car")]
    operations = []
