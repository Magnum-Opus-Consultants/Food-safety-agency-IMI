from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"

    def ready(self):
        from . import access  # noqa: F401  registers the start-up check "every route declares a permission"
