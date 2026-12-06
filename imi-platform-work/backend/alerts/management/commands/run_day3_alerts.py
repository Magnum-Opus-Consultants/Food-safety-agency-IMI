"""The day-3 CAR alerts (batch A part 2, A12; design addendum 11 v2.6, 2.4; D6, N4): ONE pass, then it stops.

    sh scripts/run-django.sh run_day3_alerts

Designed to be run once every night and once when the program starts (2.4), but NOTHING here schedules it: no cron, no launchd job, no
login item. A schedule is set only on Louis's own word. Running it twice, or missing nights, is safe: one alert per round / per CAR.
It only writes alerts; the mail helper (`run_mailer`) sends them, behind its two development locks."""
from django.core.management.base import BaseCommand

from alerts.day3 import run_day3_alerts


class Command(BaseCommand):
    help = "Write the day-3 overdue and not-issued CAR alerts (one pass; nothing schedules this)."

    def handle(self, *args, **o):
        r = run_day3_alerts()
        self.stdout.write(f"day-3 alerts: CARs checked: {r['checked']}; overdue alerts written: {r['overdue']}; "
                          f"not-issued alerts written: {r['not_issued']}; refused by the database: {r['refused']}")
