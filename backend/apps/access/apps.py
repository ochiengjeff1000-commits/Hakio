from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _sync(sender, **kwargs):
    from .catalog import sync_catalog

    sync_catalog()


class AccessConfig(AppConfig):
    name = "apps.access"
    label = "access"

    def ready(self):
        post_migrate.connect(_sync, sender=self)
