from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.access.models import Role
from apps.access.services import grant_role
from apps.audit.services import audit


class Command(BaseCommand):
    help = (
        "Make an existing HAKIO account an administrator: grants a platform role (default super_admin), and with --django-admin "
        "also lets it sign in to /django-admin/. Register the account in the app first, then run this from the server shell.\n"
        "  python manage.py make_admin you@example.com\n"
        "  python manage.py make_admin you@example.com --role marketplace_moderator"
    )

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--role", default="super_admin", help="Role slug (see apps/access/catalog.py). Default: super_admin")
        parser.add_argument("--django-admin", action="store_true", help="Also set is_staff (and, for super_admin, is_superuser) for /django-admin/")

    def handle(self, *args, email, role, django_admin, **opts):
        user = get_user_model().objects.filter(email__iexact=email.strip()).first()
        if not user:
            raise CommandError(f"No account with email {email}. Register it in the app first.")
        r = Role.objects.filter(slug=role).first()
        if not r:
            raise CommandError(f"Unknown role '{role}'. Run `python manage.py seed_rbac` if roles are missing.")
        grant_role(user, r)
        fields = []
        if django_admin or role == "super_admin":
            user.is_staff = True
            fields.append("is_staff")
            if role == "super_admin":
                user.is_superuser = True
                fields.append("is_superuser")
            user.save(update_fields=fields)
        audit(None, "role.assigned_cli", user, role=role)
        self.stdout.write(self.style.SUCCESS(f"{user.email} is now {r.name}." + (" Django admin access enabled." if fields else "")))
        self.stdout.write("Sign out and back in, then open  Admin  in the sidebar (or /app/staff).")
