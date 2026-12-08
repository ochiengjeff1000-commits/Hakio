from rest_framework.permissions import BasePermission

from apps.accounts.models import AccountStatus


class IsActiveAccount(BasePermission):
    """Fully active accounts only (UNDER_REVIEW accounts may read but not change shared state)."""

    message = "Your account status doesn't allow this action."

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.status == AccountStatus.ACTIVE)
