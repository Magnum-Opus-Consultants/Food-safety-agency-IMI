"""Fable review part 2 (18 Nov 2026), P3-3: the vet's rounds (vetcheck) and the correction marks (carcorrect) were loaded only through
ledger/urls.py. An entry point that never loads the web addresses (`run_day3_alerts --skip-checks`, `run_mailer --skip-checks`, a shell)
then counted fewer rounds than the database: the day-3 job would name the wrong round and the database refuse it (IMI60). The sweep found
one more module of the same kind: readmodel (the late-message marks in the record state). All three are now loaded in
LedgerConfig.ready(), as carviews already was (Fable P3-5, 17 Nov 2026). Invented data only (none is needed)."""
import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

CODE = r"""
import sys, django
django.setup()
assert "ledger.urls" not in sys.modules, "the web addresses were loaded: the test proves nothing"
from ledger import car, carviews
from ledger.state import STATE_HOOKS
from ledger.manager import LEDGER_VIEW_HOOKS
mods = lambda hooks: {f.__module__ for f in hooks}
need = {
    "car.ROUND_SOURCES has the vet's 'not effective'": "ledger.vetcheck" in mods(car.ROUND_SOURCES),
    "car.EFFECTIVE_CHECK_HOOKS has the vet's 'effective'": "ledger.vetcheck" in mods(car.EFFECTIVE_CHECK_HOOKS),
    "car.EXTRA_FLAG_HOOKS has the vet's late flag": "ledger.vetcheck" in mods(car.EXTRA_FLAG_HOOKS),
    "carviews.CAR_STATE_HOOKS has the vet's lines": "ledger.vetcheck" in mods(carviews.CAR_STATE_HOOKS),
    "carviews.REGISTER_HOOKS has the correction marks": "ledger.carcorrect" in mods(carviews.REGISTER_HOOKS),
    "carviews.PRINT_HOOKS has the correction marks": "ledger.carcorrect" in mods(carviews.PRINT_HOOKS),
    "STATE_HOOKS has the late-message marks": "ledger.readmodel" in mods(STATE_HOOKS),
    "LEDGER_VIEW_HOOKS has the late-message marks": "ledger.readmodel" in mods(LEDGER_VIEW_HOOKS),
}
missing = [k for k, ok in need.items() if not ok]
print("missing:", missing)
sys.exit(1 if missing else 0)
"""


class Part2HooksLoadedAtStartTests(SimpleTestCase):
    def test_the_part2_hooks_are_registered_without_loading_the_web_addresses(self):
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": os.environ.get("DJANGO_SETTINGS_MODULE", "imi.settings")}
        p = subprocess.run([sys.executable, "-c", CODE], cwd=str(Path(settings.BASE_DIR)), env=env, capture_output=True, text=True,
                           timeout=120)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
