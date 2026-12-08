import uuid

from django.conf import settings
from django.db import models


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=40, default="info")
    title = models.CharField(max_length=140)
    body = models.CharField(max_length=500, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"])]


class NotificationPreference(models.Model):
    """Security and account emails are always sent; only optional categories are switchable."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_prefs")
    product_updates = models.BooleanField(default=False)
    marketplace_activity = models.BooleanField(default=True)
    organization_activity = models.BooleanField(default=True)

    class Meta:
        db_table = "notification_preferences"


class EmailDeliveryRecord(models.Model):
    class Status(models.TextChoices):
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="+")
    to_email = models.EmailField()
    template = models.CharField(max_length=60)
    subject = models.CharField(max_length=200)
    status = models.CharField(max_length=8, choices=Status.choices)
    provider = models.CharField(max_length=80, blank=True)
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "email_delivery_records"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["to_email", "created_at"])]
