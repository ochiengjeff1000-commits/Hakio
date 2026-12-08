from django.utils import timezone

from .models import Role, RoleRequest, UserRole


def active_role_slugs(user) -> set[str]:
    return set(UserRole.objects.filter(user=user, status=UserRole.Status.ACTIVE).values_list("role__slug", flat=True))


def platform_permissions(user) -> set[str]:
    from .catalog import PERMISSIONS

    if not getattr(user, "is_authenticated", False):
        return set()
    if user.is_superuser:
        return set(PERMISSIONS)
    return set(
        UserRole.objects.filter(user=user, status=UserRole.Status.ACTIVE).values_list(
            "role__rolepermission__permission__codename", flat=True
        )
    ) - {None}


def has_platform_permission(user, codename: str) -> bool:
    return codename in platform_permissions(user)


def is_super(user) -> bool:
    return bool(user.is_superuser or "super_admin" in active_role_slugs(user))


def grant_role(user, role: Role, granted_by=None) -> UserRole:
    existing = UserRole.objects.filter(user=user, role=role, status=UserRole.Status.ACTIVE).first()
    if existing:
        return existing
    return UserRole.objects.create(user=user, role=role, granted_by=granted_by)


def revoke_role(user, role: Role, revoked_by, reason="") -> bool:
    return bool(
        UserRole.objects.filter(user=user, role=role, status=UserRole.Status.ACTIVE).update(
            status=UserRole.Status.REVOKED, revoked_by=revoked_by, revoked_at=timezone.now(), revoke_reason=reason[:300]
        )
    )


def can_assign_role(actor, target_user, role: Role) -> bool:
    """Escalation guard. Platform-scope roles need a super admin; nobody (but superusers) edits own roles."""
    if actor.is_superuser:
        return True
    if actor.pk == target_user.pk:
        return False
    if not has_platform_permission(actor, "roles.assign"):
        return False
    if role.slug == "super_admin" or role.scope == Role.Scope.PLATFORM:
        return is_super(actor)
    return True


def resolve_request(req: RoleRequest, reviewer, approve: bool, note="") -> RoleRequest:
    req.status = RoleRequest.Status.APPROVED if approve else RoleRequest.Status.REJECTED
    req.reviewed_by, req.reviewed_at, req.review_note = reviewer, timezone.now(), note[:500]
    req.save()
    if approve:
        grant_role(req.user, req.role, granted_by=reviewer)
    return req
