import uuid

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

from apps.common.storage import private_storage


class Category(models.TextChoices):
    LAPTOP = "LAPTOP", "Laptop"
    SMARTPHONE = "SMARTPHONE", "Smartphone"


class Condition(models.TextChoices):
    NEW = "NEW", "New"
    LIKE_NEW = "LIKE_NEW", "Like new"
    GOOD = "GOOD", "Good"
    FAIR = "FAIR", "Fair"
    POOR = "POOR", "Poor"


class SecurityStatus(models.TextChoices):
    CLEAR = "CLEAR", "Clear"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    REPORTED_LOST = "REPORTED_LOST", "Reported lost"
    REPORTED_STOLEN = "REPORTED_STOLEN", "Reported stolen"
    THEFT_CONFIRMED = "THEFT_CONFIRMED", "Theft confirmed"
    RECOVERED = "RECOVERED", "Recovered"
    DISPUTED = "DISPUTED", "Disputed"


# Statuses that stop listing, transfer and sale. RECOVERED and CLEAR are tradable.
BLOCKING_STATUSES = {
    SecurityStatus.UNDER_REVIEW, SecurityStatus.REPORTED_LOST, SecurityStatus.REPORTED_STOLEN,
    SecurityStatus.THEFT_CONFIRMED, SecurityStatus.DISPUTED,
}


class Brand(models.Model):
    name = models.CharField(max_length=80)

    class Meta:
        db_table = "brands"
        constraints = [models.UniqueConstraint(Lower("name"), name="brand_name_ci_unique")]

    def __str__(self):
        return self.name


class ProductModel(models.Model):
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="models")
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=12, choices=Category.choices)
    is_curated = models.BooleanField(default=False)  # staff-confirmed catalogue entry
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "product_models"
        constraints = [models.UniqueConstraint(Lower("name"), "brand", "category", name="product_model_unique")]

    def __str__(self):
        return f"{self.brand.name} {self.name}"


class IdentityStatus(models.TextChoices):
    UNVERIFIED = "UNVERIFIED", "Unverified"
    PENDING_REVIEW = "PENDING_REVIEW", "Pending review"
    VERIFIED = "VERIFIED", "Verified"
    REJECTED = "REJECTED", "Rejected"


class AuthenticityStatus(models.TextChoices):
    NOT_ASSESSED = "NOT_ASSESSED", "Not assessed"
    AUTHENTIC = "AUTHENTIC", "Assessed authentic"
    COUNTERFEIT = "COUNTERFEIT", "Assessed counterfeit"
    INCONCLUSIVE = "INCONCLUSIVE", "Inconclusive"


class Product(models.Model):
    """One persistent identity per physical device. Never recreated on resale or transfer."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hakio_id = models.CharField(max_length=20, unique=True)  # public identifier, distinct from manufacturer identifiers
    model = models.ForeignKey(ProductModel, on_delete=models.PROTECT, related_name="products")
    attributes = models.JSONField(default=dict, blank=True)  # color, storage_gb, ram_gb, year
    condition = models.CharField(max_length=10, choices=Condition.choices, default=Condition.GOOD)
    # Five independent facts. None implies another.
    identity_status = models.CharField(max_length=16, choices=IdentityStatus.choices, default=IdentityStatus.UNVERIFIED, db_index=True)
    identity_verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    identity_verified_at = models.DateTimeField(null=True, blank=True)
    identity_method = models.CharField(max_length=60, blank=True)
    authenticity_status = models.CharField(max_length=14, choices=AuthenticityStatus.choices, default=AuthenticityStatus.NOT_ASSESSED)
    authenticity_method = models.CharField(max_length=30, blank=True)  # PHYSICAL_INSPECTION | PARTNER_ATTESTATION (no manufacturer API exists)
    authenticity_assessed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    authenticity_assessed_at = models.DateTimeField(null=True, blank=True)
    security_status = models.CharField(max_length=16, choices=SecurityStatus.choices, default=SecurityStatus.CLEAR, db_index=True)
    registered_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products"

    @property
    def is_blocked(self):
        return self.security_status in BLOCKING_STATUSES


class IdentifierKind(models.TextChoices):
    SERIAL = "SERIAL", "Serial number"
    IMEI = "IMEI", "IMEI"
    IMEI2 = "IMEI2", "Second IMEI"


class ProductIdentifier(models.Model):
    """Manufacturer-issued identifiers, kept distinct from the HAKIO ID. Unique across all products, so one
    physical identifier can never back two HAKIO identities. Immutable through user endpoints."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="identifiers")
    kind = models.CharField(max_length=6, choices=IdentifierKind.choices)
    value = models.CharField(max_length=40)
    normalized = models.CharField(max_length=40, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "product_identifiers"
        constraints = [
            models.UniqueConstraint(fields=["kind", "normalized"], name="identifier_unique_per_kind"),
            models.UniqueConstraint(fields=["product", "kind"], name="one_identifier_per_kind_per_product"),
        ]


class OwnershipRecord(models.Model):
    """Who holds the product. A claim made at registration is CLAIMED, not proof; staff can mark VERIFIED."""

    class Status(models.TextChoices):
        CLAIMED = "CLAIMED", "Claimed"
        VERIFIED = "VERIFIED", "Verified"
        ENDED = "ENDED", "Ended"

    class Basis(models.TextChoices):
        REGISTRATION_CLAIM = "REGISTRATION_CLAIM", "Registration claim"
        TRANSFER = "TRANSFER", "Transfer"
        STAFF_RESOLUTION = "STAFF_RESOLUTION", "Staff resolution"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="ownerships")
    owner_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    owner_org = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # snapshot so history survives account deletion
    owner_label = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CLAIMED)
    basis = models.CharField(max_length=20, choices=Basis.choices, default=Basis.REGISTRATION_CLAIM)
    is_current = models.BooleanField(default=True)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "ownership_records"
        ordering = ["-started_at"]
        constraints = [models.UniqueConstraint(fields=["product"], condition=models.Q(is_current=True), name="one_current_owner")]


class ProductEvidence(models.Model):
    class Kind(models.TextChoices):
        PHOTO = "PHOTO", "Product photograph"
        PURCHASE = "PURCHASE", "Purchase evidence"
        OWNERSHIP = "OWNERSHIP", "Ownership evidence"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="evidence")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    file = models.FileField(upload_to="product_evidence", storage=private_storage)
    content_type = models.CharField(max_length=30)
    note = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUBMITTED)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    review_note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "product_evidence"
        ordering = ["-created_at"]


class SecurityStatusEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="security_history")
    from_status = models.CharField(max_length=16)
    to_status = models.CharField(max_length=16)
    reason = models.CharField(max_length=200, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "security_status_events"
        ordering = ["-created_at"]
