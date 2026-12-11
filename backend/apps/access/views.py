from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.common.permissions import IsActiveAccount
from apps.notifications.services import notify

from .models import Role, RoleRequest, UserRole
from .permissions import PlatformPermission
from .services import (active_role_slugs, can_assign_role, grant_role, has_platform_permission, platform_permissions, resolve_request,
                       revoke_role)

User = get_user_model()


def _role_dict(r: Role):
    return {"slug": r.slug, "name": r.name, "description": r.description, "scope": r.scope,
            "privileged": r.is_privileged, "requestable": r.self_service, "instant": r.auto_approve}


class RoleCatalogView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        return Response([_role_dict(r) for r in Role.objects.all()])


class MyRolesView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        mine = active_role_slugs(request.user)
        return Response([_role_dict(r) for r in Role.objects.filter(slug__in=mine)])


class RoleRequestListCreateView(APIView):
    permission_classes = [IsActiveAccount]

    def _row(self, r):
        return {"id": str(r.id), "role": r.role.slug, "role_name": r.role.name, "user": r.user.username, "status": r.status,
                "reason": r.reason, "review_note": r.review_note, "created_at": r.created_at}

    @extend_schema(responses=dict)
    def get(self, request):
        qs = RoleRequest.objects.select_related("role", "user")
        if request.query_params.get("scope") == "review":
            if not has_platform_permission(request.user, "roles.approve_requests"):
                raise ApiError("forbidden", "You don't have permission to review role requests.", 403)
            qs = qs.filter(status=RoleRequest.Status.PENDING)
        else:
            qs = qs.filter(user=request.user)
        return Response([self._row(r) for r in qs[:100]])

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        role = Role.objects.filter(slug=request.data.get("role")).first()
        # Only roles flagged self-service can be requested. Platform/staff roles never can.
        if role is None or not role.self_service:
            raise ApiError("validation_error", "That role can't be requested.", 400, {"role": ["That role can't be requested."]})
        if role.slug in active_role_slugs(request.user):
            raise ApiError("conflict", "You already have this role.", 409)
        if RoleRequest.objects.filter(user=request.user, role=role, status=RoleRequest.Status.PENDING).exists():
            raise ApiError("conflict", "You already have a pending request for this role.", 409)
        req = RoleRequest.objects.create(user=request.user, role=role, reason=str(request.data.get("reason", ""))[:500])
        if role.auto_approve and not role.is_privileged:
            resolve_request(req, None, True, "Granted automatically")
            audit(request.user, "role.auto_granted", req, request, role=role.slug)
        else:
            audit(request.user, "role.requested", req, request, role=role.slug)
        return Response(self._row(req), status=201)


class RoleRequestReviewView(APIView):
    permission_classes = [PlatformPermission("roles.approve_requests")]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, request_id):
        req = RoleRequest.objects.select_related("role", "user").filter(id=request_id).first()
        if not req or req.status != RoleRequest.Status.PENDING:
            raise ApiError("not_found", "Pending request not found.", 404)
        if req.user_id == request.user.id and not request.user.is_superuser:
            raise ApiError("forbidden", "You can't review your own request.", 403)
        decision = request.data.get("decision")
        if decision not in ("approve", "reject"):
            raise ApiError("validation_error", "decision must be approve or reject.", 400)
        if decision == "approve" and not can_assign_role(request.user, req.user, req.role) and not (
            req.role.scope != Role.Scope.PLATFORM and has_platform_permission(request.user, "roles.approve_requests")
        ):
            raise ApiError("forbidden", "You can't grant this role.", 403)
        resolve_request(req, request.user, decision == "approve", str(request.data.get("note", "")))
        audit(request.user, f"role.request_{decision}d", req, request, role=req.role.slug, user=str(req.user_id))
        notify(req.user, "account", f"Role request {'approved' if decision == 'approve' else 'declined'}",
               f"Your request for the {req.role.name} role was {'approved' if decision == 'approve' else 'declined'}.", email=True)
        return Response({"status": req.status})


class UserRoleAssignView(APIView):
    permission_classes = [PlatformPermission("roles.assign")]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, user_id):
        target = User.objects.filter(pk=user_id).first()
        role = Role.objects.filter(slug=request.data.get("role")).first()
        if not target or not role:
            raise ApiError("not_found", "User or role not found.", 404)
        if not can_assign_role(request.user, target, role):
            audit(request.user, "role.assign_denied", target, request, role=role.slug)
            raise ApiError("forbidden", "You can't assign this role.", 403)
        grant_role(target, role, granted_by=request.user)
        audit(request.user, "role.assigned", target, request, role=role.slug)
        return Response({"roles": sorted(active_role_slugs(target))}, status=201)


class UserRoleRevokeView(APIView):
    permission_classes = [PlatformPermission("roles.assign")]

    @extend_schema(responses=dict)
    def delete(self, request, user_id, role_slug):
        target = User.objects.filter(pk=user_id).first()
        role = Role.objects.filter(slug=role_slug).first()
        if not target or not role:
            raise ApiError("not_found", "User or role not found.", 404)
        if not can_assign_role(request.user, target, role):
            audit(request.user, "role.revoke_denied", target, request, role=role.slug)
            raise ApiError("forbidden", "You can't revoke this role.", 403)
        if not revoke_role(target, role, request.user, str(request.data.get("reason", ""))):
            raise ApiError("not_found", "User doesn't hold this role.", 404)
        audit(request.user, "role.revoked", target, request, role=role.slug)
        return Response(status=204)


class StaffOverviewView(APIView):
    """Headline counts for the admin console. Each block appears only if the signed-in staff member holds the permission for it."""

    @extend_schema(responses=dict)
    def get(self, request):
        perms = platform_permissions(request.user)
        if not perms:
            raise ApiError("forbidden", "You don't have permission to perform this action.", 403)
        out: dict = {"roles": sorted(active_role_slugs(request.user)), "django_admin": bool(request.user.is_staff)}
        if "accounts.view_users" in perms:
            users = User.objects.all()
            out["users"] = {"total": users.count(), "active": users.filter(status="ACTIVE").count(),
                            "under_review": users.filter(status="UNDER_REVIEW").count(), "suspended": users.filter(status="SUSPENDED").count()}
        if perms & {"trust.review_reports", "trust.resolve_conflicts", "products.verify_identity"}:
            from apps.products.models import Product, ProductEvidence
            from apps.trust.models import Appeal, IdentityConflict, SecurityReport
            out["products"] = {"total": Product.objects.count(),
                               "open_reports": SecurityReport.objects.filter(status__in=["SUBMITTED", "UNDER_REVIEW"]).count(),
                               "open_appeals": Appeal.objects.filter(status="OPEN").count(),
                               "open_conflicts": IdentityConflict.objects.filter(status="OPEN").count(),
                               "evidence_waiting": ProductEvidence.objects.filter(status="SUBMITTED").count()}
        if "organizations.review_verification" in perms or "organizations.view_all" in perms:
            from apps.organizations.models import Organization
            out["organizations"] = {"total": Organization.objects.count(), "pending": Organization.objects.filter(verification_status__in=["PENDING", "UNDER_REVIEW"]).count()}
        if "roles.approve_requests" in perms:
            out["role_requests_pending"] = RoleRequest.objects.filter(status="PENDING").count()
        if "marketplace.moderate" in perms:
            from apps.marketplace.models import Listing, ListingReport, OrderDispute
            out["marketplace"] = {"active_listings": Listing.objects.filter(status="ACTIVE").count(),
                                  "open_reports": ListingReport.objects.filter(status="OPEN").count(),
                                  "open_disputes": OrderDispute.objects.filter(status="OPEN").count()}
        return Response(out)
