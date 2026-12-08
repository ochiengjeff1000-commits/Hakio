import uuid

from django.conf import settings
from django.db import models


class AIInteraction(models.Model):
    """Audit trail of AI use. Stores what/who/how long, never the prompt or the output text (which may hold personal data)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    feature = models.CharField(max_length=40, db_index=True)
    status = models.CharField(max_length=12)  # OK | ERROR
    error = models.CharField(max_length=60, blank=True)
    latency_ms = models.PositiveIntegerField(default=0)
    subject = models.CharField(max_length=64, blank=True)  # e.g. product/report id the output was about
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ai_interactions"
        ordering = ["-created_at"]


class TranslationBundle(models.Model):
    """Machine-translated UI strings, cached so each language is generated once. Staff can edit and mark reviewed."""

    language = models.CharField(max_length=6, unique=True)
    strings = models.JSONField(default=dict)
    source_hash = models.CharField(max_length=64)  # hash of the English catalogue it was generated from
    reviewed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "translation_bundles"


class RiskSignal(models.Model):
    """A reason a moderator may want to look at a listing or conversation. Signals never act on their own."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        DISMISSED = "DISMISSED", "Dismissed"
        ACTIONED = "ACTIONED", "Action taken"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey("marketplace.Listing", on_delete=models.CASCADE, related_name="risk_signals")
    kind = models.CharField(max_length=40)
    source = models.CharField(max_length=10, default="RULE")  # RULE | AI
    detail = models.CharField(max_length=300)
    score = models.PositiveSmallIntegerField(default=50)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    review_note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "risk_signals"
        ordering = ["-score", "-created_at"]
        constraints = [models.UniqueConstraint(fields=["listing", "kind"], condition=models.Q(status="OPEN"), name="one_open_signal_per_kind")]
