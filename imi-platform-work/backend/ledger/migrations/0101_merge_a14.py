"""Batch A part 2 integration (18 Nov 2026): joins the A14 line (ledger/0070-0071, the vet's check on site) to the rest of the ledger
graph (ledger/0100: A9 and the Fable fixes). Graph only, no operation.

WARNING (merge hazard 1): ledger/0061 (A9) and ledger/0071 (A14) BOTH replace imi_guard_nc_review (0071 also imi_car_current_round). With
the two lines side by side, whichever Django happens to apply last wins and the other rule is silently lost. ledger/0102 re-creates both
functions with the two changes joined; it depends on this migration, so it always runs after both.
"""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("ledger", "0100_merge_a9_and_fable_fixes"), ("ledger", "0071_nc_vet_check_rules")]
    operations = []
