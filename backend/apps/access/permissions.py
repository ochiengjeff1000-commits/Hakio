from rest_framework.permissions import BasePermission

from .services import has_platform_permission


def PlatformPermission(codename: str):
    """Build a DRF permission class requiring a platform permission. Enforced server-side."""

    class _Perm(BasePermission):
        message = "You don't have permission to perform this action."

        def has_permission(self, request, view):
            return bool(request.user and request.user.is_authenticated and has_platform_permission(request.user, codename))

    _Perm.__name__ = f"Requires_{codename.replace('.', '_')}"
    return _Perm
