from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _sync(sender, **kwargs):
    from apps.access.catalog import ORG_ROLES

    from .models import OrganizationRole

    for slug, (name, rank, perms) in ORG_ROLES.items():
        OrganizationRole.objects.update_or_create(slug=slug, organization=None,
                                                  defaults={"name": name, "rank": rank, "permissions": perms,
                                                            "is_system": True})


class OrganizationsConfig(AppConfig):
    name = "apps.organizations"
    label = "organizations"

    def ready(self):
        post_migrate.connect(_sync, sender=self)
