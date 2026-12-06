"""The reporting worker: keeps the daily totals up to date and makes the large reports. A separate process, so reporting never
competes with the inspectors' requests inside the web program.

    manage.py report_worker --once      one pass (refresh the changed days, run the queued report jobs), then stop
    manage.py report_worker             a pass every --every seconds (default 5 for jobs; the totals every --refresh-every, default 60)

Run it as its own low-priority service (like imi-mailer) or from a timer with --once. It reads the ledger and writes only the report
tables; it never writes a ledger row."""
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from reports import jobs
from reports.refresh import refresh


class Command(BaseCommand):
    help = "Refresh the report totals and make queued (large) reports in the background."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--every", type=int, default=5)
        parser.add_argument("--refresh-every", type=int, default=60)

    def handle(self, *args, **o):
        last_refresh = 0.0
        while True:
            now = time.monotonic()
            if o["once"] or now - last_refresh >= o["refresh_every"]:
                r = refresh(allow_rebuild=True)
                last_refresh = now
                if r.get("days") or o["once"]:
                    self.stdout.write(f"report totals: {r.get('days', 0)} abattoir-day(s) refreshed"
                                      + (", busy" if r.get("busy") else "") + (", rebuilt for a new finding list" if r.get("lists_changed") else ""))
            n = jobs.process()
            if n or o["once"]:
                self.stdout.write(f"report jobs made: {n}")
            if o["once"]:
                return
            close_old_connections()                       # between passes: a fresh database connection for the next one
            time.sleep(max(1, o["every"]))
