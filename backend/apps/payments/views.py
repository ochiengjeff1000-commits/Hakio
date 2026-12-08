import json
import uuid

from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.services import has_platform_permission
from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.common.permissions import IsActiveAccount
from apps.marketplace.models import Order
from apps.organizations.services import get_membership, member_can

from . import services as svc
from .models import Payment, Plan, Refund, Subscription
from .providers import all_providers, enabled_providers, get_provider


def plan_dict(p):
    return {"id": p.id, "code": p.code, "name": p.name, "description": p.description, "amount": str(p.amount), "currency": p.currency, "interval": p.interval,
            "max_org_products": p.max_org_products}


def payment_dict(p):
    return {"id": str(p.id), "purpose": p.purpose, "provider": p.provider, "amount": str(p.amount), "currency": p.currency, "status": p.status, "failure_reason": p.failure_reason,
            "receipt": p.provider_receipt, "created_at": p.created_at, "completed_at": p.completed_at, "subscription_id": str(p.subscription_id) if p.subscription_id else None,
            "order_id": str(p.order_id) if p.order_id else None, "refunds": [{"id": str(r.id), "status": r.status, "amount": str(r.amount)} for r in p.refunds.all()]}


def need(user, perm):
    if not has_platform_permission(user, perm):
        raise ApiError("forbidden", "You don't have permission to perform this action.", 403)


class ProvidersView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        on = enabled_providers()
        return Response({"providers": [{"code": p.code, "label": p.label, "currencies": sorted(p.currencies), "needs_phone": p.needs_phone} for p in on.values()],
                         "configured": bool(on), "marketplace_onplatform_payments": settings.MARKETPLACE_ONPLATFORM_PAYMENTS,
                         "message": "" if on else "No payment provider is configured on this server yet."})


class PlansView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        return Response([plan_dict(p) for p in Plan.objects.filter(is_active=True)])

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        need(request.user, "plans.manage")
        d = request.data
        try:
            from decimal import Decimal
            from django.db import transaction
            if Plan.objects.filter(code=str(d.get("code", "")).strip().lower()[:40]).exists():
                raise ApiError("conflict", "A plan with that code already exists.", 409)
            plan = Plan.objects.create(code=str(d["code"]).strip().lower()[:40], name=str(d["name"])[:80], description=str(d.get("description", ""))[:300],
                                       amount=Decimal(str(d["amount"])), currency=str(d["currency"]).upper()[:3], interval=d.get("interval", "MONTH"),
                                       max_org_products=int(d.get("max_org_products", 0)))
        except (KeyError, ValueError, ArithmeticError):
            raise ApiError("validation_error", "code, name, amount and currency are required.", 400)
        audit(request.user, "plan.created", plan, request)
        return Response(plan_dict(plan), status=201)


class SubscriptionsView(APIView):
    throttle_scope = "payment_create"

    @extend_schema(responses=dict)
    def get(self, request):
        org_id = request.query_params.get("organization")
        m = get_membership(request.user, org_id) if org_id else None
        if not m or not member_can(m, "org.billing.manage"):
            raise ApiError("not_found", "Organization not found.", 404)
        return Response([{"id": str(s.id), "plan": plan_dict(s.plan), "status": s.status, "current_period_end": s.current_period_end}
                         for s in Subscription.objects.filter(organization_id=org_id).select_related("plan")])

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        m = get_membership(request.user, request.data.get("organization_id"))
        if not m or not member_can(m, "org.billing.manage"):
            raise ApiError("not_found", "Organization not found.", 404)
        plan = Plan.objects.filter(pk=request.data.get("plan_id")).first()
        if not plan:
            raise ApiError("not_found", "Plan not found.", 404)
        key = request.headers.get("Idempotency-Key") or str(uuid.uuid4())
        pay = svc.start_subscription(request.user, m.organization, plan, str(request.data.get("provider", "")), key, request.data.get("phone"), request.data.get("return_url"))
        res = getattr(pay, "_result", None)
        return Response({**payment_dict(pay), "redirect_url": res.redirect_url if res else None, "message": res.message if res else ""}, status=201)


class OrderPayView(APIView):
    throttle_scope = "payment_create"
    permission_classes = [IsActiveAccount]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        o = Order.objects.filter(pk=pk).first()
        if not o:
            raise ApiError("not_found", "Order not found.", 404)
        key = request.headers.get("Idempotency-Key") or str(uuid.uuid4())
        pay = svc.start_order_payment(request.user, o, str(request.data.get("provider", "")), key, request.data.get("phone"), request.data.get("return_url"))
        res = getattr(pay, "_result", None)
        return Response({**payment_dict(pay), "redirect_url": res.redirect_url if res else None, "message": res.message if res else ""}, status=201)


class MyPaymentsView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        return Response([payment_dict(p) for p in Payment.objects.filter(payer=request.user).prefetch_related("refunds")[:100]])


class PaymentDetailView(APIView):
    @extend_schema(responses=dict)
    def get(self, request, pk):
        p = Payment.objects.filter(pk=pk, payer=request.user).prefetch_related("refunds").first()
        if not p:
            raise ApiError("not_found", "Payment not found.", 404)
        return Response(payment_dict(p))


class RefundRequestView(APIView):
    throttle_scope = "payment_create"

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        p = Payment.objects.filter(pk=pk).first()
        if not p:
            raise ApiError("not_found", "Payment not found.", 404)
        r = svc.request_refund(request.user, p, request.data.get("amount", p.amount), str(request.data.get("reason", "")).strip() or "No reason given")
        return Response({"id": str(r.id), "status": r.status}, status=201)


@extend_schema(exclude=True)
class MpesaCallbackView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes: list = []

    def post(self, request, token):
        providers = all_providers()
        prov = providers.get("mpesa")
        if not prov or not prov.is_configured():
            raise ApiError("not_found", "Not found.", 404)
        evt = prov.parse_webhook(request, token)
        svc.apply_provider_event("mpesa", evt)
        return Response({"ResultCode": 0, "ResultDesc": "Accepted"})  # always acknowledge so Safaricom stops retrying


@extend_schema(exclude=True)
class StripeWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes: list = []

    def post(self, request):
        prov = all_providers().get("stripe")
        if not prov or not prov.is_configured():
            raise ApiError("not_found", "Not found.", 404)
        svc.apply_provider_event("stripe", prov.parse_webhook(request))
        return Response({"received": True})


@extend_schema(exclude=True)
class TestWebhookView(APIView):
    """Only routed when the test-only fake provider is configured (never in production settings)."""
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes: list = []

    def post(self, request):
        prov = all_providers().get("fake")
        if not prov:
            raise ApiError("not_found", "Not found.", 404)
        svc.apply_provider_event("fake", prov.parse_webhook(request))
        return Response({"ok": True})


class StaffPaymentsView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        need(request.user, "payments.view_all")
        refunds = Refund.objects.filter(status__in=["REQUESTED", "APPROVED"]).select_related("payment", "requested_by")
        pays = Payment.objects.select_related("payer")[:50]
        return Response({"refunds": [{"id": str(r.id), "payment_id": str(r.payment_id), "amount": str(r.amount), "currency": r.payment.currency, "reason": r.reason, "status": r.status,
                                      "provider": r.payment.provider, "requested_by": r.requested_by.username if r.requested_by else None, "refunds_supported": getattr(all_providers().get(r.payment.provider), "refunds_supported", False)}
                                     for r in refunds],
                         "payments": [{**payment_dict(p), "payer": p.payer.username} for p in pays]})

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        need(request.user, "payments.manage_refunds")
        r = Refund.objects.select_related("payment").filter(pk=pk).first()
        if not r:
            raise ApiError("not_found", "Refund not found.", 404)
        svc.decide_refund(r, request.user, request.data.get("decision"), str(request.data.get("note", "")), str(request.data.get("external_reference", "")))
        return Response({"status": r.status})
