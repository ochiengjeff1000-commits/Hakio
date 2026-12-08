from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.access.models import Role
from apps.access.services import grant_role
from apps.audit.services import audit


class Command(BaseCommand):
    help = "Grant a platform role from the server shell (the only way to create the first super_admin)."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("role")

    def handle(self, *args, email, role, **opts):
        user = get_user_model().objects.filter(email__iexact=email).first()
        r = Role.objects.filter(slug=role).first()
        if not user or not r:
            raise CommandError("Unknown user or role.")
        grant_role(user, r)
        audit(None, "role.assigned_cli", user, role=role)
        self.stdout.write(self.style.SUCCESS(f"Granted {role} to {user.email}"))
