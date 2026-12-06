"""Fable review 17 Nov 2026, the cheap P3 items (P3-1 to P3-5). Each needs a hand-made call or an odd start-up today; each is closed
here test-first. P3-6 to P3-9 are left for later (see the agent report). Invented data only."""
import os
import subprocess
import sys
import uuid
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError

from ledger.models import DailyRecord, NcCheck, NcDueChange, NcReview

from .helpers import now_sa, raw_sql, record_id_for
from .test_car_a8_review_and_close import A8Case


class P3_5CarviewsLoadedAtStartTests(A8Case):
    def test_the_car_hooks_are_registered_without_loading_the_web_addresses(self):
        """`manage.py run_mailer --skip-checks` (or any entry point that never loads ledger/urls.py) must still see the CARs and the
        Follow-up box in the record state (the Morning report mail's CAR lines)."""
        code = ("import django; django.setup(); from ledger.state import STATE_HOOKS; import sys; "
                "names = [f.__name__ for f in STATE_HOOKS]; print(names); sys.exit(0 if {'car_state', 'follow_up_state'} <= set(names) else 1)")
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": os.environ.get("DJANGO_SETTINGS_MODULE", "imi.settings")}
        p = subprocess.run([sys.executable, "-c", code], cwd=str(Path(settings.BASE_DIR)), env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
