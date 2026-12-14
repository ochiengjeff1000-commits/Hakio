import uuid

from django.conf import settings
from django.db import models


class Plan(models.Model):
    """Staff-defined. HAKIO ships no prices: you decide plans and amounts (documentation/PAYMENTS.md)."""

    class Interval(models.TextChoices):
        MONTH = "MONTH", "Monthly"
        YEAR = "YEAR", "Yearly"

    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=300, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    interval = models.CharField(max_length=5, choices=Interval.choices, default=Interval.MONTH)
    max_org_products = models.PositiveIntegerField(default=0)  # entitlement enforced when an organization registers products; 0 = unlimited
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "plans"
        ordering = ["amount"]


class Subscription(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Awaiting payment"
        ACTIVE = "ACTIVE", "Active"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "subscriptions"
        ordering = ["-created_at"]


class Payment(models.Model):
    class Status(models.TextChoices):
        CREATED = "CREATED", "Created"
        PENDING = "PENDING", "Awaiting customer"
        SUCCEEDED = "SUCCEEDED", "Succeeded"
        FAILED = "FAILED", "Failed"
        CANCELLED = "CANCELLED", "Cancelled"
        REFUNDED = "REFUNDED", "Refunded"

    class Purpose(models.TextChoices):
        SUBSCRIPTION = "SUBSCRIPTION", "Subscription"
        MARKETPLACE_ORDER = "MARKETPLACE_ORDER", "Marketplace order"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payments")
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    provider = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CREATED, db_index=True)
    idempotency_key = models.CharField(max_length=80)
    provider_reference = models.CharField(max_length=120, blank=True, db_index=True)  # CheckoutRequestID / Stripe session id
    provider_receipt = models.CharField(max_length=80, blank=True)  # M-Pesa receipt / Stripe payment intent
    phone_last4 = models.CharField(max_length=4, blank=True)
    seller_payout_status = models.CharField(max_length=12, blank=True)  # QUEUED | PENDING | PAID | FAILED
    seller_payout_tracking_id = models.CharField(max_length=120, blank=True)
    seller_payout_receipt = models.CharField(max_length=80, blank=True)
    seller_payout_failure_reason = models.CharField(max_length=300, blank=True)
    failure_reason = models.CharField(max_length=300, blank=True)
    subscription = models.ForeignKey(Subscription, null=True, blank=True, on_delete=models.PROTECT, related_name="payments")
    order = models.ForeignKey("marketplace.Order", null=True, blank=True, on_delete=models.PROTECT, related_name="payments")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "payments"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["payer", "idempotency_key"], name="payment_idempotency_unique")]


class PaymentEvent(models.Model):
    """Append-only log of everything a provider told us. event_key makes callback processing idempotent."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment = models.ForeignKey(Payment, null=True, on_delete=models.SET_NULL, related_name="events")
    provider = models.CharField(max_length=20)
    event_key = models.CharField(max_length=200, unique=True)
    kind = models.CharField(max_length=60)
    payload = models.JSONField(default=dict)
    processed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payment_events"
        ordering = ["-created_at"]


class Refund(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        PROCESSED = "PROCESSED", "Refunded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REQUESTED)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    review_note = models.CharField(max_length=500, blank=True)
    external_reference = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "refunds"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["payment"], condition=models.Q(status__in=["REQUESTED", "APPROVED"]), name="one_open_refund_per_payment")]
