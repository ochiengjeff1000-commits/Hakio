from django.core.management.base import BaseCommand

from apps.access.catalog import sync_catalog


class Command(BaseCommand):
    help = "Create/refresh permissions and roles (also runs automatically after migrate)."

    def handle(self, *args, **opts):
        sync_catalog()
        self.stdout.write(self.style.SUCCESS("RBAC catalog synced."))
