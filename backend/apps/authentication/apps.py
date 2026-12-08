from django.apps import AppConfig


class AuthenticationConfig(AppConfig):
    name = "apps.authentication"
    label = "authentication"

    def ready(self):
        from . import schema  # noqa: F401  (registers the OpenAPI auth scheme)
