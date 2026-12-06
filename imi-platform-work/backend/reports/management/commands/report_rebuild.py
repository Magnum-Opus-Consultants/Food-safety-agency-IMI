"""Throw the report totals away and make them again from the ledger (they are derived data: nothing is lost).

    manage.py report_rebuild                          every day
    manage.py report_rebuild --from 2026-10-01 --to 2026-10-31

Run once after the first deploy, and after the official finding list changes (report_worker also notices a new list and does it).
It reads the ledger only; it never writes a ledger row."""
import datetime

from django.core.management.base import BaseCommand, CommandError

from reports.refresh import rebuild


class Command(BaseCommand):
    help = "Rebuild the report totals (daily totals per abattoir, finding, species and measure) from the ledger."

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="date_from")
        parser.add_argument("--to", dest="date_to")

    def handle(self, *args, **o):
        try:
            a = datetime.date.fromisoformat(o["date_from"]) if o.get("date_from") else None
            b = datetime.date.fromisoformat(o["date_to"]) if o.get("date_to") else None
        except ValueError:
            raise CommandError("--from and --to are dates YYYY-MM-DD")
        r = rebuild(a, b)
        if r.get("busy"):
            raise CommandError("another refresh is running (report_worker or a rebuild): try again in a minute")
        self.stdout.write(f"report totals rebuilt: {r['days']} abattoir-day(s)")
