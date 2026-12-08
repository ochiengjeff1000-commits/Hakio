from django.contrib.auth import get_user_model
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.services import has_platform_permission
from apps.common.exceptions import ApiError
from apps.common.helpers import validated
from apps.common.permissions import IsActiveAccount
from apps.organizations.models import Organization
from apps.organizations.services import get_membership, member_can
from apps.products.models import Product
from apps.products.services import can_manage_product, valid_hakio_id

from . import services as svc
from .models import EventKind, LifecycleEvent, OwnershipTransfer

User = get_user_model()
OWNER_KINDS = {EventKind.REPAIR, EventKind.WARRANTY, EventKind.CONDITION_CHANGED}


def event_dict(e, staff=False):
    d = {"id": str(e.id), "kind": e.kind, "summary": e.summary, "occurred_at": e.occurred_at, "source": e.source, "visibility": e.visibility,
         "organization": e.organization_label, "details": e.details}
    if staff:
        d["recorded_by"] = e.recorded_by.username if e.recorded_by else None
    return d


class EventIn(serializers.Serializer):
    kind = serializers.ChoiceField(choices=[k for k in EventKind.choices if k[0] in OWNER_KINDS])
    summary = serializers.CharField(max_length=300)
    occurred_at = serializers.DateTimeField(required=False)
    public = serializers.BooleanField(required=False, default=False)
    warranty_ends_on = serializers.DateField(required=False)


class ProductEventsView(APIView):
    @extend_schema(responses=dict)
    def get(self, request, pk):
        from apps.products.views import get_product
        p = get_product(request.user, pk)
        staff = any(has_platform_permission(request.user, x) for x in ("products.verify_identity", "trust.review_reports", "trust.resolve_conflicts"))
        qs = p.events.all() if staff else p.events.exclude(visibility="STAFF")
        return Response([event_dict(e, staff) for e in qs])

    @extend_schema(request=EventIn, responses=dict)
    def post(self, request, pk):
        from apps.products.views import get_product
        p = get_product(request.user, pk, manage=True)
        d = validated(EventIn, request.data)
        if d.get("occurred_at") and d["occurred_at"] > timezone.now():
            raise ApiError("validation_error", "The date can't be in the future.", 400, {"occurred_at": ["Can't be in the future."]})
        details = {"warranty_ends_on": str(d["warranty_ends_on"])} if d.get("warranty_ends_on") else {}
        e = svc.record(p, d["kind"], d["summary"], source=LifecycleEvent.Source.OWNER, actor=request.user, occurred_at=d.get("occurred_at"),
                       visibility="PUBLIC" if d["public"] else "OWNER", details=details)
        return Response(event_dict(e), status=201)


class OrgEventIn(serializers.Serializer):
    hakio_id = serializers.CharField(max_length=20)
    kind = serializers.ChoiceField(choices=[k for k in EventKind.choices if k[0] in ("MANUFACTURED", "IMPORTED", "DISTRIBUTED", "RETAIL_SALE", "REPAIR", "WARRANTY")])
    summary = serializers.CharField(max_length=300)
    occurred_at = serializers.DateTimeField(required=False)
    warranty_ends_on = serializers.DateField(required=False)


class OrgEventView(APIView):
    throttle_scope = "marketplace_write"
    permission_classes = [IsActiveAccount]

    @extend_schema(request=OrgEventIn, responses=dict)
    def post(self, request, org_id):
        m = get_membership(request.user, org_id)
        if not m:
            raise ApiError("not_found", "Organization not found.", 404)
        if not member_can(m, "org.lifecycle.write"):
            raise ApiError("forbidden", "You don't have permission to record lifecycle events.", 403)
        d = validated(OrgEventIn, request.data)
        code = d["hakio_id"].upper()
        p = Product.objects.filter(hakio_id=code).first() if valid_hakio_id(code) else None
        if not p:
            raise ApiError("not_found", "No product found for that HAKIO ID.", 404)
        details = {"warranty_ends_on": str(d["warranty_ends_on"])} if d.get("warranty_ends_on") else {}
        e = svc.record_org_event(p, m.organization, request.user, d["kind"], d["summary"], d.get("occurred_at"), details)
        from apps.audit.services import audit
        audit(request.user, "lifecycle.org_event", e, request, product=p.hakio_id, kind=d["kind"])
        return Response(event_dict(e), status=201)


# ------------------------------------------------------------------- transfers
def transfer_dict(t, user):
    return {"id": str(t.id), "product_id": str(t.product_id), "hakio_id": t.product.hakio_id, "product": f"{t.product.model.brand.name} {t.product.model.name}",
            "from": t.from_user.username if t.from_user else None, "to": t.to_user.username if t.to_user else None, "status": t.status, "note": t.note,
            "block_reason": t.block_reason, "direction": "in" if t.to_user_id == user.pk else "out", "created_at": t.created_at, "expires_at": t.expires_at,
            "via_order": bool(t.order_id)}


class ProductTransferView(APIView):
    permission_classes = [IsActiveAccount]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        from apps.products.views import get_product
        p = get_product(request.user, pk, manage=True)
        to = User.objects.filter(username__iexact=str(request.data.get("to_username", "")).strip(), status="ACTIVE").first()
        if not to:
            raise ApiError("recipient_unavailable", "We couldn't find an active HAKIO account with that username.", 400, {"to_username": ["Not found."]})
        if p.orders.filter(status__in=["AWAITING_PAYMENT", "PAYMENT_CONFIRMED", "HANDED_OVER", "DISPUTED"]).exists():
            raise ApiError("conflict", "This product is part of an open marketplace order.", 409)
        t = svc.create_transfer(p, request.user, to, str(request.data.get("note", "")))
        return Response(transfer_dict(t, request.user), status=201)


class TransferListView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        from django.db.models import Q
        qs = OwnershipTransfer.objects.filter(Q(from_user=request.user) | Q(to_user=request.user)).select_related("product__model__brand", "from_user", "to_user")[:100]
        return Response([transfer_dict(svc._expire(t), request.user) for t in qs])


class TransferActionView(APIView):
    permission_classes = [IsActiveAccount]

    @extend_schema(request=None, responses=dict)
    def post(self, request, pk, action):
        t = OwnershipTransfer.objects.select_related("product__model__brand", "from_user", "to_user").filter(pk=pk).first()
        if not t or request.user.pk not in (t.from_user_id, t.to_user_id) and not can_manage_product(request.user, t.product):
            raise ApiError("not_found", "Transfer not found.", 404)
        if t.order_id:
            raise ApiError("conflict", "This transfer belongs to a marketplace order and completes when the buyer confirms receipt.", 409)
        if action == "accept":
            svc.accept_transfer(t, request.user)
        elif action in ("decline", "cancel"):
            svc.decline_or_cancel(t, request.user)
        else:
            raise ApiError("not_found", "Unknown action.", 404)
        t.refresh_from_db()
        return Response(transfer_dict(t, request.user))
