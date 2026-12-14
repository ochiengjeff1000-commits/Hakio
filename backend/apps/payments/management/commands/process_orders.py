from django.core.management.base import BaseCommand

from apps.payments.services import reconcile_pending, reconcile_seller_payouts


class Command(BaseCommand):
    help = "Reconcile pending provider payments and apply confirmed results to orders or subscriptions."

    def handle(self, *args, **options):
        count = reconcile_pending()
        payouts = reconcile_seller_payouts()
        self.stdout.write(self.style.SUCCESS(
            f"Processed pending payments; reconciled {count} payment(s) and updated {payouts} seller payout(s)."))
