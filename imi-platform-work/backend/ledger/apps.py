from django.apps import AppConfig


class LedgerConfig(AppConfig):
    name = "ledger"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from . import decisions  # noqa: F401  registers the item 7 message types
        from . import production  # noqa: F401  registers the item 8 probe kind
        from . import conflicts  # noqa: F401  item 13: first change wins
        from . import corrections  # noqa: F401  item 14: close and corrections
        from . import corrective  # noqa: F401  form v2: corrective action and sign-off (addendum 08 3.3)
        from . import disease  # noqa: F401  form v2: notifiable disease steps and case numbers (addendum 08 3.5)
        from . import vet  # noqa: F401  vet slice 2: the vet's decision on a detained carcass (addendum 08 4.3 to 4.6, R28 to R30)
        from . import carviews  # noqa: F401  Fable P3-5 (17 Nov 2026): the CARs and the Follow-up box in the record state, whatever the entry point
        # Fable part 2 P3-3 (18 Nov 2026): the rest that ledger/urls.py used to load first, in the same order, so every entry point (the day-3
        # job and the mailer with --skip-checks, a shell) counts the same rounds and shows the same marks as the web program and the database
        from . import carcorrect  # noqa: F401  A9: the corrected wording and level, its print, register and state marks
        from . import vetcheck  # noqa: F401  A14: the vet's check on site in the rounds, the status, the prints and the state
        from . import readmodel  # noqa: F401  the late-message marks in the record state and the ledger view
