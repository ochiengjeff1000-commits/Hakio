import uuid

from django.conf import settings
from django.db import models

from apps.common.storage import private_storage


class IdentityVerification(models.Model):
    """Human identity verification: deliberately separate from email verification and from any
    product verification. Documents are collected only when a specific transaction, business or
    compliance need justifies it; no collection flow exists in this release."""

    class Status(models.TextChoices):
        NOT_STARTED = "NOT_STARTED", "Not started"
        PENDING = "PENDING", "Pending"
        UNDER_REVIEW = "UNDER_REVIEW", "Under review"
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"
        EXPIRED = "EXPIRED", "Expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="identity_verification")
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.NOT_STARTED, db_index=True)
    reason = models.CharField(max_length=300, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "identity_verifications"


class VerificationEvidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    verification = models.ForeignKey(IdentityVerification, on_delete=models.CASCADE, related_name="evidence")
    kind = models.CharField(max_length=60)
    file = models.FileField(upload_to="verification_evidence", storage=private_storage)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "verification_evidence"


class VerificationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    verification = models.ForeignKey(IdentityVerification, on_delete=models.CASCADE, related_name="events")
    from_status = models.CharField(max_length=14, blank=True)
    to_status = models.CharField(max_length=14)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "verification_events"
        ordering = ["-created_at"]
