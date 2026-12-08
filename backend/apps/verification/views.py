from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.models import OrganizationMember
from apps.verification.models import IdentityVerification


class VerificationStatusView(APIView):
    """Each kind of verification is reported separately on purpose. There is no single 'verified' flag."""

    @extend_schema(responses=dict)
    def get(self, request):
        u = request.user
        idv = IdentityVerification.objects.filter(user=u).first()
        orgs = OrganizationMember.objects.select_related("organization").filter(user=u, status="ACTIVE")
        return Response({
            "email": {"status": "VERIFIED" if u.email_verified else "NOT_VERIFIED", "address": u.email,
                      "verified_at": u.email_verified_at},
            "phone": {"status": "NOT_VERIFIED", "provided": bool(getattr(u.profile, "phone", "")),
                      "note": "Phone numbers are stored for contact only and are not verified."},
            "identity": {"status": idv.status if idv else "NOT_STARTED", "reason": idv.reason if idv else ""},
            "organizations": [{"id": str(m.organization_id), "name": m.organization.legal_name,
                               "status": m.organization.verification_status} for m in orgs],
            "product": {"available": False,
                        "note": "Product identity, authenticity, ownership and security status will be reported "
                                "separately when product registration launches."},
        })
