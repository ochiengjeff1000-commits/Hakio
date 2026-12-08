from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.permissions import PlatformPermission
from apps.accounts.models import AccountStatus
from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.common.permissions import IsActiveAccount
from apps.notifications.services import notify

from .models import (Organization, OrganizationMember, OrganizationRole, OrganizationVerification, VerificationStatus)
from .serializers import (MemberSerializer, OrganizationSerializer, OrganizationUpdateSerializer, VerificationSerializer)
from .services import get_membership, member_can

User = get_user_model()
M = OrganizationMember


def _require(user, org_id, perm):
    member = get_membership(user, org_id)
    if member is None:
        raise ApiError("not_found", "Organization not found.", 404)  # don't reveal other orgs exist
    if not member_can(member, perm):
        raise ApiError("forbidden", "You don't have permission to do that in this organization.", 403)
    return member


class OrganizationListView(APIView):
    @extend_schema(responses=OrganizationSerializer(many=True))
    def get(self, request):
        orgs = Organization.objects.filter(members__user=request.user, members__status=M.Status.ACTIVE)
        return Response(OrganizationSerializer(orgs, many=True).data)


class OrganizationDetailView(APIView):
    @extend_schema(responses=OrganizationSerializer)
    def get(self, request, org_id):
        member = _require(request.user, org_id, "org.view")
        data = OrganizationSerializer(member.organization).data
        data["my_role"], data["my_permissions"] = member.role.slug, member.role.permissions
        return Response(data)

    @extend_schema(request=OrganizationUpdateSerializer, responses=OrganizationSerializer)
    def patch(self, request, org_id):
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        member = _require(request.user, org_id, "org.update")
        s = OrganizationUpdateSerializer(member.organization, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        audit(request.user, "organization.updated", member.organization, request, fields=sorted(s.validated_data))
        return Response(OrganizationSerializer(member.organization).data)


class MemberListView(APIView):
    @extend_schema(responses=MemberSerializer(many=True))
    def get(self, request, org_id):
        _require(request.user, org_id, "org.members.view")
        qs = M.objects.select_related("user", "role").filter(
            organization_id=org_id, status__in=[M.Status.ACTIVE, M.Status.INVITED]).order_by("-role__rank", "created_at")
        return Response(MemberSerializer(qs, many=True).data)

    @extend_schema(request=dict, responses=dict)
    def post(self, request, org_id):
        """Invite an existing HAKIO account. Everyone gets their own login; nothing is shared."""
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        actor = _require(request.user, org_id, "org.members.manage")
        role = OrganizationRole.objects.filter(slug=request.data.get("role", "employee"), organization=None).first()
        if role is None:
            raise ApiError("validation_error", "Unknown role.", 400, {"role": ["Unknown role."]})
        if role.rank >= actor.role.rank:
            raise ApiError("forbidden", "You can only assign roles below your own.", 403)
        ident = str(request.data.get("identifier", "")).strip()
        target = User.objects.filter(Q(email__iexact=ident) | Q(username__iexact=ident),
                                     status=AccountStatus.ACTIVE).first() if ident else None
        if target and target.pk != request.user.pk:
            existing = M.objects.filter(organization_id=org_id, user=target).first()
            if existing is None or existing.status in (M.Status.DECLINED, M.Status.REMOVED):
                m = existing or M(organization_id=org_id, user=target)
                m.role, m.status, m.invited_by = role, M.Status.INVITED, request.user
                m.job_title = str(request.data.get("job_title", ""))[:120]
                m.save()
                notify(target, "organization", "Organization invitation",
                       f"{actor.organization.legal_name} invited you to join as {role.name}.")
                audit(request.user, "organization.member_invited", actor.organization, request, role=role.slug)
        # identical answer whether or not an eligible account exists
        return Response({"detail": "If an eligible HAKIO account matches, an invitation has been sent."}, status=202)


class MemberDetailView(APIView):
    def _target(self, request, org_id, member_id, actor):
        target = M.objects.select_related("role", "user").filter(
            id=member_id, organization_id=org_id, status__in=[M.Status.ACTIVE, M.Status.INVITED]).first()
        if not target:
            raise ApiError("not_found", "Member not found.", 404)
        if target.user_id == request.user.id:
            raise ApiError("forbidden", "You can't change your own membership.", 403)
        if target.role.rank >= actor.role.rank:
            raise ApiError("forbidden", "You can only manage members below your own role.", 403)
        return target

    @extend_schema(request=dict, responses=MemberSerializer)
    def patch(self, request, org_id, member_id):
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        actor = _require(request.user, org_id, "org.members.manage")
        target = self._target(request, org_id, member_id, actor)
        role = OrganizationRole.objects.filter(slug=request.data.get("role"), organization=None).first()
        if role is None:
            raise ApiError("validation_error", "Unknown role.", 400, {"role": ["Unknown role."]})
        if role.rank >= actor.role.rank:
            raise ApiError("forbidden", "You can only assign roles below your own.", 403)
        target.role = role
        target.save(update_fields=["role", "updated_at"])
        audit(request.user, "organization.member_role_changed", actor.organization, request, member=str(target.id), role=role.slug)
        return Response(MemberSerializer(target).data)

    @extend_schema(responses=None)
    def delete(self, request, org_id, member_id):
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        actor = _require(request.user, org_id, "org.members.manage")
        target = self._target(request, org_id, member_id, actor)
        target.status = M.Status.REMOVED
        target.save(update_fields=["status", "updated_at"])
        audit(request.user, "organization.member_removed", actor.organization, request, member=str(target.id))
        return Response(status=204)


class MyInvitationsView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        rows = M.objects.select_related("organization", "role").filter(user=request.user, status=M.Status.INVITED)
        return Response([{"id": str(m.id), "organization": m.organization.legal_name, "role": m.role.name,
                          "created_at": m.created_at} for m in rows])


class InvitationRespondView(APIView):
    permission_classes = [IsActiveAccount]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, member_id):
        m = M.objects.filter(id=member_id, user=request.user, status=M.Status.INVITED).first()
        if not m:
            raise ApiError("not_found", "Invitation not found.", 404)
        accept = bool(request.data.get("accept"))
        m.status = M.Status.ACTIVE if accept else M.Status.DECLINED
        m.save(update_fields=["status", "updated_at"])
        audit(request.user, "organization.invitation_" + ("accepted" if accept else "declined"), m.organization, request)
        return Response({"status": m.status})


class OrganizationVerificationView(APIView):
    @extend_schema(responses=VerificationSerializer(many=True))
    def get(self, request, org_id):
        _require(request.user, org_id, "org.view")
        return Response(VerificationSerializer(OrganizationVerification.objects.filter(organization_id=org_id), many=True).data)

    @extend_schema(request=dict, responses=VerificationSerializer)
    def post(self, request, org_id):
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        member = _require(request.user, org_id, "org.verification.submit")
        org = member.organization
        if org.verification_status in (VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW, VerificationStatus.VERIFIED):
            raise ApiError("conflict", "A verification is already in progress or complete.", 409)
        with transaction.atomic():
            v = OrganizationVerification.objects.create(organization=org, submitted_by=request.user,
                                                        submitted_note=str(request.data.get("note", ""))[:500])
            org.verification_status = VerificationStatus.PENDING
            org.save(update_fields=["verification_status", "updated_at"])
        audit(request.user, "organization.verification_submitted", org, request)
        return Response(VerificationSerializer(v).data, status=201)


class AdminOrganizationListView(APIView):
    permission_classes = [PlatformPermission("organizations.view_all")]

    @extend_schema(responses=dict)
    def get(self, request):
        qs = Organization.objects.all().order_by("-created_at")
        if request.query_params.get("status"):
            qs = qs.filter(verification_status=request.query_params["status"])
        return Response(OrganizationSerializer(qs[:100], many=True).data)


class AdminOrganizationReviewView(APIView):
    permission_classes = [PlatformPermission("organizations.review_verification")]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, org_id):
        org = Organization.objects.filter(pk=org_id).first()
        v = org and org.verifications.filter(status__in=[VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW]).first()
        if not v:
            raise ApiError("not_found", "No open verification for this organization.", 404)
        decision = request.data.get("decision")
        mapping = {"review": VerificationStatus.UNDER_REVIEW, "approve": VerificationStatus.VERIFIED,
                   "reject": VerificationStatus.REJECTED}
        if decision not in mapping:
            raise ApiError("validation_error", "decision must be review, approve or reject.", 400)
        note = str(request.data.get("note", ""))[:500]
        if decision == "reject" and not note:
            raise ApiError("validation_error", "A reason is required when rejecting.", 400, {"note": ["Required."]})
        if org.members.filter(user=request.user, status=M.Status.ACTIVE).exists():
            raise ApiError("forbidden", "You can't review your own organization.", 403)
        v.status, v.reviewed_by, v.review_note, v.reviewed_at = mapping[decision], request.user, note, timezone.now()
        v.save()
        org.verification_status = mapping[decision]
        org.save(update_fields=["verification_status", "updated_at"])
        audit(request.user, f"organization.verification_{decision}", org, request, note=note)
        owner = M.objects.filter(organization=org, role__slug="owner").select_related("user").first()
        if owner:
            notify(owner.user, "organization", f"Verification {mapping[decision].label.lower()}",
                   f"Verification for {org.legal_name} is now: {mapping[decision].label}.", email=True)
        return Response({"verification_status": org.verification_status})
