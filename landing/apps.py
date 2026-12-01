from django.apps import AppConfig


class LandingConfig(AppConfig):
    name = 'landing'

    def ready(self):
        # Register deployment and system checks
        try:
            from . import checks  # noqa: F401
        except ImportError:
            pass
