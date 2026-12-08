import uuid

from django.conf import settings
from django.db import models


class EventKind(models.TextChoices):
    MANUFACTURED = "MANUFACTURED", "Manufactured"
    IMPORTED = "IMPORTED", "Imported"
    DISTRIBUTED = "DISTRIBUTED", "Distributed"
    RETAIL_SALE = "RETAIL_SALE", "Retail sale"
    REGISTERED = "REGISTERED", "Registered on HAKIO"
    IDENTITY_VERIFIED = "IDENTITY_VERIFIED", "Identity verified"
    AUTHENTICITY_ASSESSED = "AUTHENTICITY_ASSESSED", "Authenticity assessed"
    OWNERSHIP_TRANSFERRED = "OWNERSHIP_TRANSFERRED", "Ownership transferred"
    REPAIR = "REPAIR", "Repair or maintenance"
    WARRANTY = "WARRANTY", "Warranty recorded"
    CONDITION_CHANGED = "CONDITION_CHANGED", "Condition updated"
    SECURITY_STATUS_CHANGED = "SECURITY_STATUS_CHANGED", "Security status changed"
    LISTED = "LISTED", "Listed for sale"


# Which verified organization types may assert which supply-chain events.
ORG_EVENT_RULES = {
    EventKind.MANUFACTURED: {"MANUFACTURER"},
    EventKind.IMPORTED: {"IMPORTER"},
    EventKind.DISTRIBUTED: {"DISTRIBUTOR", "IMPORTER", "MANUFACTURER"},
    EventKind.RETAIL_SALE: {"RETAILER"},
    EventKind.REPAIR: {"REPAIR_CENTRE", "MANUFACTURER", "RETAILER"},
    EventKind.WARRANTY: {"MANUFACTURER", "RETAILER", "REPAIR_CENTRE"},
}


class LifecycleEvent(models.Model):
    """Append-only history. `source` says who is vouching; HAKIO never upgrades a self-reported event to fact."""

    class Source(models.TextChoices):
        OWNER = "OWNER", "Reported by owner"
        ORGANIZATION = "ORGANIZATION", "Asserted by verified organization"
        STAFF = "STAFF", "Recorded by HAKIO staff"
        SYSTEM = "SYSTEM", "Recorded by HAKIO system"

    class Visibility(models.TextChoices):
        PUBLIC = "PUBLIC", "Public passport"
        OWNER = "OWNER", "Owner and staff"
        STAFF = "STAFF", "Staff only"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=26, choices=EventKind.choices)
    source = models.CharField(max_length=14, choices=Source.choices)
    visibility = models.CharField(max_length=6, choices=Visibility.choices, default=Visibility.PUBLIC)
    occurred_at = models.DateTimeField()
    summary = models.CharField(max_length=300)
    details = models.JSONField(default=dict, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    organization_label = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "lifecycle_events"
        ordering = ["-occurred_at", "-created_at"]
        indexes = [models.Index(fields=["product", "-occurred_at"])]

    def save(self, *a, **k):
        if not self._state.adding:
            raise RuntimeError("Lifecycle events are append-only.")
        super().save(*a, **k)

    def delete(self, *a, **k):
        raise RuntimeError("Lifecycle events are append-only.")


class OwnershipTransfer(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"
        BLOCKED = "BLOCKED", "Blocked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="transfers")
    from_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="transfers_out")
    from_org = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    to_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="transfers_in")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    note = models.CharField(max_length=300, blank=True)
    block_reason = models.CharField(max_length=120, blank=True)
    order = models.ForeignKey("marketplace.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="transfers")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ownership_transfers"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["product"], condition=models.Q(status="PENDING"), name="one_pending_transfer")]
