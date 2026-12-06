"""Batch A part 2 integration (18 Nov 2026): joins people/0030 (A9: nc.correct_24h for the rm role) and people/0040 (A14: vet.nc_check
for the vet role). Graph only, no operation: the two add different permissions to different roles."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("people", "0030_car_correct_24h_permission"), ("people", "0040_vet_nc_check_permission")]
    operations = []
