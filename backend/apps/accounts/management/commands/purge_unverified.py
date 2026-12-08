from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.models import AccountStatus, User


class Command(BaseCommand):
    help = "Delete accounts that never verified their email (default: older than 48h). Run daily via cron."

    def add_arguments(self, parser):
        parser.add_argument("--hours", type=int, default=48)

    def handle(self, *args, hours, **opts):
        cutoff = timezone.now() - timedelta(hours=hours)
        qs = User.objects.filter(status=AccountStatus.PENDING_EMAIL_VERIFICATION, email_verified_at__isnull=True,
                                 date_joined__lt=cutoff)
        n = qs.count()
        qs.delete()
        self.stdout.write(f"Removed {n} unverified account(s).")
