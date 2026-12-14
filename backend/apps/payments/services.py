from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.notifications.services import notify

from .models import Payment, PaymentEvent, Plan, Refund, Subscription
from .providers import ProviderError, enabled_providers, get_provider


def org_product_limit(org) -> int:
    """0 means unlimited. Active plan entitlement overrides the free limit."""
    sub = Subscription.objects.filter(organization=org, status="ACTIVE", current_period_end__gt=timezone.now()).select_related("plan").first()
    if sub:
        return sub.plan.max_org_products
    return settings.FREE_ORG_PRODUCT_LIMIT


def start_subscription(user, org, plan, provider_code, idempotency_key, phone=None, return_url=None) -> Payment:
    if not plan.is_active:
        raise ApiError("validation_error", "That plan isn't available.", 400)
    existing = Payment.objects.filter(payer=user, idempotency_key=idempotency_key).first()
    if existing:  # same request replayed: return the original, never charge twice
        return existing
    if Subscription.objects.filter(organization=org, status="ACTIVE", current_period_end__gt=timezone.now()).exists():
        raise ApiError("conflict", "This organization already has an active subscription.", 409)
    provider = get_provider(provider_code)
    if plan.currency not in provider.currencies:
        raise ApiError("currency_not_supported", f"{provider.label} can't take payments in {plan.currency}.", 400)
    with transaction.atomic():
        sub = Subscription.objects.create(organization=org, plan=plan)
        payment = Payment.objects.create(payer=user, purpose=Payment.Purpose.SUBSCRIPTION, provider=provider.code, amount=plan.amount, currency=plan.currency,
                                         idempotency_key=idempotency_key, subscription=sub)
    return _initiate(payment, provider, phone, return_url)  # outside the transaction: a FAILED record must survive the error


def _initiate(payment, provider, phone, return_url):
    try:
        result = provider.initiate(payment, phone=phone, return_url=return_url)
    except ProviderError as exc:
        payment.status, payment.failure_reason = Payment.Status.FAILED, str(exc)[:300]
        payment.save()
        raise ApiError("payment_initiation_failed", str(exc), 502)
    payment.provider_reference, payment.status = result.reference, Payment.Status.PENDING
    payment.save()
    payment._result = result
    return payment


def start_order_payment(user, order, provider_code, idempotency_key, phone=None, return_url=None) -> Payment:
    if not settings.MARKETPLACE_ONPLATFORM_PAYMENTS or order.payment_mode != "PLATFORM":
        raise ApiError("onplatform_payments_disabled", "This order is paid directly to the seller, not through HAKIO.", 403)
    if order.buyer_id != user.pk or order.status != "AWAITING_PAYMENT":
        raise ApiError("not_found", "Order not found.", 404)
    if provider_code != "intasend":
        raise ApiError("validation_error", "Marketplace M-Pesa payments must use IntaSend so the seller payout can be tracked.", 400)
    if not settings.INTASEND_AUTO_PAYOUTS or not order.listing.payout_phone:
        raise ApiError("onplatform_payments_disabled", "This listing isn't configured for automatic M-Pesa seller payouts.", 403)
    existing = Payment.objects.filter(payer=user, idempotency_key=idempotency_key).first()
    if existing:
        return existing
    provider = get_provider(provider_code)
    if order.currency not in provider.currencies:
        raise ApiError("currency_not_supported", f"{provider.label} can't take payments in {order.currency}.", 400)
    with transaction.atomic():
        payment = Payment.objects.create(payer=user, purpose=Payment.Purpose.MARKETPLACE_ORDER, provider=provider.code, amount=order.price,
                                         currency=order.currency, idempotency_key=idempotency_key, order=order)
    return _initiate(payment, provider, phone, return_url)


def _fulfil(payment):
    if payment.subscription_id:
        sub = payment.subscription
        days = 365 if sub.plan.interval == "YEAR" else 30
        start = max(timezone.now(), sub.current_period_end or timezone.now())
        sub.status, sub.started_at, sub.current_period_end = "ACTIVE", sub.started_at or timezone.now(), start + timedelta(days=days)
        sub.save()
        for m in sub.organization.members.filter(status="ACTIVE", role__slug="owner").select_related("user"):
            notify(m.user, "billing", "Subscription active", f"{sub.plan.name} is active for {sub.organization.legal_name}.", email=True)
    if payment.order_id:
        o = payment.order
        if o.status == "AWAITING_PAYMENT":  # payment confirmed; ownership still needs seller handover + buyer receipt
            o.status, o.payment_confirmed_at = "PAYMENT_CONFIRMED", timezone.now()
            o.save(update_fields=["status", "payment_confirmed_at"])
            notify(o.seller, "marketplace", "Buyer paid through HAKIO", "Arrange handover, then report it in the order.", email=True)
        if payment.provider == "intasend" and payment.seller_payout_status != "PAID":
            payment.seller_payout_status = payment.seller_payout_status or "QUEUED"
            payment.save(update_fields=["seller_payout_status", "updated_at"])
            transaction.on_commit(lambda payment_id=payment.pk: initiate_seller_payout(payment_id))


def initiate_seller_payout(payment_id):
    """Start one idempotent IntaSend B2C payout after the collection is provider-confirmed."""
    if not settings.INTASEND_AUTO_PAYOUTS:
        return
    with transaction.atomic():
        payment = Payment.objects.select_for_update().select_related("order__listing", "order__seller").filter(pk=payment_id).first()
        if not payment or payment.status != Payment.Status.SUCCEEDED or payment.provider != "intasend" or not payment.order_id:
            return
        if payment.seller_payout_status in ("PENDING", "PAID", "FAILED"):
            return
        phone = payment.order.listing.payout_phone
        if not phone:
            payment.seller_payout_status = "FAILED"
            payment.seller_payout_failure_reason = "seller_payout_number_missing"
            payment.save(update_fields=["seller_payout_status", "seller_payout_failure_reason", "updated_at"])
            return
        provider = enabled_providers().get("intasend")
        if not provider:
            return
        try:
            collection = provider.verify(payment)
        except ProviderError:
            return
        if not collection or collection.get("status") != "succeeded" or collection.get("clearing_status") != "AVAILABLE":
            # Collections can be confirmed before the wallet balance is available for disbursement.
            return
        try:
            result = provider.send_seller_payout(payment, phone)
        except ProviderError as exc:
            payment.seller_payout_status = "FAILED"
            payment.seller_payout_failure_reason = str(exc)[:300]
            payment.save(update_fields=["seller_payout_status", "seller_payout_failure_reason", "updated_at"])
            return
        payment.seller_payout_tracking_id = result["tracking_id"]
        payment.seller_payout_status = "PENDING"
        payment.seller_payout_failure_reason = ""
        payment.save(update_fields=["seller_payout_tracking_id", "seller_payout_status", "seller_payout_failure_reason", "updated_at"])


def reconcile_seller_payouts() -> int:
    """Start queued payouts and poll IntaSend until the seller payout has a final result."""
    if not settings.INTASEND_AUTO_PAYOUTS:
        return 0
    n = 0
    qs = Payment.objects.filter(provider="intasend", purpose=Payment.Purpose.MARKETPLACE_ORDER,
                                status=Payment.Status.SUCCEEDED).exclude(seller_payout_status__in=("PAID", "FAILED"))
    for payment in qs.select_related("order__listing")[:100]:
        if not payment.seller_payout_tracking_id:
            initiate_seller_payout(payment.pk)
            n += 1
            continue
        provider = enabled_providers().get("intasend")
        if not provider:
            continue
        try:
            result = provider.verify_seller_payout(payment.seller_payout_tracking_id)
        except ProviderError:
            continue
        if not result or result["status"] == "pending":
            continue
        Payment.objects.filter(pk=payment.pk, seller_payout_status="PENDING").update(
            seller_payout_status="PAID" if result["status"] == "succeeded" else "FAILED",
            seller_payout_receipt=result.get("receipt", "")[:80],
            seller_payout_failure_reason="" if result["status"] == "succeeded" else result.get("reason", "payout_failed")[:300],
        )
        n += 1
    return n


@transaction.atomic
def apply_provider_event(provider_code, evt: dict) -> Payment | None:
    """Idempotent: each provider event key is processed at most once. SUCCEEDED requires matching amount."""
    if evt.get("status") == "ignored":
        return None
    try:
        with transaction.atomic():
            log = PaymentEvent.objects.create(provider=provider_code, event_key=evt["event_key"], kind=evt.get("reason", "")[:60], payload=evt.get("raw", {}))
    except IntegrityError:
        return None  # duplicate delivery
    payment = Payment.objects.select_for_update().filter(provider=provider_code, provider_reference=evt["reference"]).first()
    if not payment:
        return None
    log.payment = payment
    if payment.status in (Payment.Status.SUCCEEDED, Payment.Status.REFUNDED):
        log.processed = True
        log.save()
        return payment
    status = evt["status"]
    if status == "succeeded":
        if evt.get("amount") is not None and Decimal(str(evt["amount"])) != payment.amount.quantize(Decimal("1")) and Decimal(str(evt["amount"])) != payment.amount:
            # amount mismatch: never credit
            payment.status, payment.failure_reason = Payment.Status.FAILED, "amount_mismatch"
            payment.save()
            log.save()
            return payment
        provider = enabled_providers().get(provider_code)
        if provider and provider_code == "mpesa" and settings.MPESA_VERIFY_CALLBACKS:
            try:
                confirmed = provider.verify(payment)
            except ProviderError:
                confirmed = None
            if not confirmed or confirmed["status"] != "succeeded":
                log.event_key = f"{log.event_key}:unconfirmed:{log.id.hex[:8]}"  # keep the record, free the key for the genuine callback
                log.save()
                return payment
        payment.status, payment.provider_receipt, payment.completed_at = Payment.Status.SUCCEEDED, evt.get("receipt", "")[:80], timezone.now()
        payment.save()
        _fulfil(payment)
    elif status == "failed":
        payment.status, payment.failure_reason = Payment.Status.FAILED, (evt.get("reason") or "failed")[:300]
        payment.save()
        if payment.subscription_id and payment.subscription.status == "PENDING":
            payment.subscription.status = "CANCELLED"
            payment.subscription.save(update_fields=["status"])
    log.processed = True
    log.save()
    audit(None, f"payment.{status}", payment, None, provider=provider_code)
    return payment


def reconcile_pending(older_than_minutes=3) -> int:
    """Ask the provider about payments still pending (lost callbacks). Run from cron; see PAYMENTS.md."""
    n = 0
    cutoff = timezone.now() - timedelta(minutes=older_than_minutes)
    for p in Payment.objects.filter(status="PENDING", created_at__lt=cutoff):
        provider = enabled_providers().get(p.provider)
        if not provider:
            continue
        try:
            res = provider.verify(p)
        except ProviderError:
            continue
        if res:
            apply_provider_event(p.provider, {"event_key": f"reconcile:{p.provider_reference}:{res['status']}", "reference": p.provider_reference,
                                              "status": res["status"], "amount": res.get("amount"), "receipt": res.get("receipt", ""),
                                              "reason": res.get("reason", ""), "raw": res})
            n += 1
        elif p.created_at < timezone.now() - timedelta(hours=1):
            p.status, p.failure_reason = Payment.Status.FAILED, "timed_out"
            p.save()
    return n


def request_refund(user, payment, amount, reason) -> Refund:
    if payment.payer_id != user.pk:
        raise ApiError("not_found", "Payment not found.", 404)
    if payment.status != Payment.Status.SUCCEEDED:
        raise ApiError("conflict", "Only completed payments can be refunded.", 409)
    amount = Decimal(amount)
    if amount <= 0 or amount > payment.amount:
        raise ApiError("validation_error", "Refund amount must be between 0 and the amount paid.", 400, {"amount": ["Invalid amount."]})
    if Refund.objects.filter(payment=payment, status__in=["REQUESTED", "APPROVED"]).exists():
        raise ApiError("conflict", "A refund is already open for this payment.", 409)
    r = Refund.objects.create(payment=payment, amount=amount, reason=reason[:500], requested_by=user)
    audit(user, "refund.requested", r, None)
    return r


@transaction.atomic
def decide_refund(refund, staff, decision, note="", external_reference=""):
    refund = Refund.objects.select_for_update().select_related("payment").get(pk=refund.pk)
    if decision == "reject":
        if refund.status not in ("REQUESTED", "APPROVED"):
            raise ApiError("conflict", "Refund already closed.", 409)
        if not note.strip():
            raise ApiError("validation_error", "A written reason is required.", 400)
        refund.status = "REJECTED"
    elif decision == "approve":
        if refund.status != "REQUESTED":
            raise ApiError("conflict", "Refund isn't awaiting approval.", 409)
        if refund.requested_by_id == staff.pk:
            raise ApiError("forbidden", "You can't approve your own refund request.", 403)
        refund.status = "APPROVED"
    elif decision == "process":
        if refund.status != "APPROVED":
            raise ApiError("conflict", "Approve the refund first.", 409)
        provider = enabled_providers().get(refund.payment.provider)
        ref = external_reference.strip()
        if provider and provider.refunds_supported and not ref:
            try:
                ref = provider.refund(refund.payment, refund.amount)
            except ProviderError as exc:
                raise ApiError("refund_failed", str(exc), 502)
        if not ref:  # e.g. M-Pesa: money returned out-of-band; staff must record the real reference
            raise ApiError("validation_error", "Enter the provider reference of the refund you issued (M-Pesa reversals are done in the Safaricom portal).", 400, {"external_reference": ["Required."]})
        refund.status, refund.external_reference, refund.processed_at = "PROCESSED", ref[:120], timezone.now()
        if refund.amount == refund.payment.amount:
            refund.payment.status = Payment.Status.REFUNDED
            refund.payment.save(update_fields=["status", "updated_at"])
    else:
        raise ApiError("validation_error", "decision must be approve, reject or process.", 400)
    refund.reviewed_by, refund.review_note = staff, note[:500] or refund.review_note
    refund.save()
    audit(staff, f"refund.{decision}", refund, None)
    if refund.requested_by:
        notify(refund.requested_by, "billing", f"Refund {refund.get_status_display().lower()}", note[:200], email=True)
    return refund
