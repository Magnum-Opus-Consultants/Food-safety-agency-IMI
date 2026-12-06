from django.apps import AppConfig


class RegisterConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "register"

    def ready(self):
        """The abattoir's own answer to a CAR is shown where the office reads the CAR: on the ledger's register line (and its print) and
        in words on the ledger view. Through the ledger's own extension lists (its hooks), never by changing the ledger's code; each
        added once. (Not in the phone's record state: the inspector is told by an in-app line instead.)"""
        from ledger import carviews, manager

        from . import views
        for hooks, fn in ((carviews.REGISTER_HOOKS, views.register_answers), (manager.LEDGER_VIEW_HOOKS, views.ledger_words)):
            if fn not in hooks:
                hooks.append(fn)
