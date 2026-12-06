"""The mail helper: run_mailer --once (one pass) or run_mailer (a pass every 10 seconds until stopped with Ctrl+C).
Nothing starts it on its own: no schedule, no login item."""
import time

from django.core.management.base import BaseCommand, CommandError

from alerts.mailer import MailerRefused, assert_safe_backend, run_once


class Command(BaseCommand):
    help = "Send queued alert deliveries (development: to the file catcher only)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--every", type=int, default=10)

    def handle(self, *args, **o):
        try:
            assert_safe_backend()
            while True:
                n = run_once()
                self.stdout.write(f"mailer: {n} deliveries handled")
                if o["once"]:
                    return
                time.sleep(max(2, o["every"]))
        except MailerRefused as e:
            raise CommandError(str(e))
