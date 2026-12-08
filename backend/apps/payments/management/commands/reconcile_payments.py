from django.core.management.base import BaseCommand

from apps.payments.services import reconcile_pending


class Command(BaseCommand):
    help = "Ask providers about payments still pending (lost callbacks). Run every few minutes from cron."

    def handle(self, *args, **opts):
        self.stdout.write(f"Reconciled {reconcile_pending()} payment(s).")
