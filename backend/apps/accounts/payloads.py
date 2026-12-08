from apps.access.services import active_role_slugs, platform_permissions
from apps.notifications.models import Notification
from apps.organizations.models import OrganizationMember
from apps.verification.models import IdentityVerification

from .serializers import ProfileSerializer


def build_me(user) -> dict:
    profile = getattr(user, "profile", None)
    memberships = (OrganizationMember.objects.select_related("organization", "role")
                   .filter(user=user, status=OrganizationMember.Status.ACTIVE))
    idv = IdentityVerification.objects.filter(user=user).values_list("status", flat=True).first() or "NOT_STARTED"
    return {
        "id": str(user.id),
        "email": user.email,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "account_type": user.account_type,
        "status": user.status,
        "email_verified": user.email_verified,
        "identity_verification": idv,
        "profile": ProfileSerializer(profile).data if profile else None,
        "roles": sorted(active_role_slugs(user)),
        "permissions": sorted(platform_permissions(user)),  # informational: the server enforces them
        "organizations": [
            {"id": str(m.organization_id), "name": m.organization.legal_name, "role": m.role.slug,
             "role_name": m.role.name, "permissions": m.role.permissions,
             "verification_status": m.organization.verification_status}
            for m in memberships
        ],
        "unread_notifications": Notification.objects.filter(user=user, read_at__isnull=True).count(),
        "date_joined": user.date_joined,
    }
