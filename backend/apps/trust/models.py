import uuid

from django.conf import settings
from django.db import models

from apps.common.storage import private_storage


class SecurityReport(models.Model):
    """A lost/stolen report is an allegation until staff confirm it. Reporter details are never shown publicly."""

    class Kind(models.TextChoices):
        LOST = "LOST", "Lost"
        STOLEN = "STOLEN", "Stolen"

    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        UNDER_REVIEW = "UNDER_REVIEW", "Under review"
        CONFIRMED = "CONFIRMED", "Confirmed"
        REJECTED = "REJECTED", "Rejected"
        RECOVERED = "RECOVERED", "Recovered"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="reports")
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="security_reports")
    kind = models.CharField(max_length=6, choices=Kind.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SUBMITTED, db_index=True)
    description = models.TextField(max_length=2000)
    incident_date = models.DateField()
    location = models.CharField(max_length=200, blank=True)
    police_reference = models.CharField(max_length=80, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    recovery_requested = models.BooleanField(default=False)
    recovery_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "security_reports"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["product", "reporter"], condition=models.Q(status__in=["SUBMITTED", "UNDER_REVIEW"]),
                                               name="one_open_report_per_reporter_product")]


class ReportEvidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.ForeignKey(SecurityReport, on_delete=models.CASCADE, related_name="evidence")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    file = models.FileField(upload_to="report_evidence", storage=private_storage)
    content_type = models.CharField(max_length=30)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "report_evidence"


class Appeal(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        UPHELD = "UPHELD", "Original decision upheld"
        OVERTURNED = "OVERTURNED", "Original decision overturned"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.ForeignKey(SecurityReport, on_delete=models.CASCADE, related_name="appeals")
    filed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reason = models.TextField(max_length=2000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    review_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "appeals"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["report", "filed_by"], condition=models.Q(status="OPEN"), name="one_open_appeal")]


class IdentityConflict(models.Model):
    """Someone tried to register an identifier that already belongs to a HAKIO identity."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        RESOLVED = "RESOLVED", "Resolved"

    class Resolution(models.TextChoices):
        DISMISSED = "DISMISSED", "Existing record stands"
        OWNERSHIP_TRANSFERRED = "OWNERSHIP_TRANSFERRED", "Ownership assigned to claimant"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="conflicts")
    claimant = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="identity_conflicts")
    identifier_kind = models.CharField(max_length=6)
    claim_note = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    resolution = models.CharField(max_length=24, choices=Resolution.choices, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    resolution_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "identity_conflicts"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["product", "claimant"], condition=models.Q(status="OPEN"), name="one_open_conflict_per_claimant")]


class ConflictEvidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conflict = models.ForeignKey(IdentityConflict, on_delete=models.CASCADE, related_name="evidence")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    file = models.FileField(upload_to="conflict_evidence", storage=private_storage)
    content_type = models.CharField(max_length=30)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "conflict_evidence"


class InvestigationCase(models.Model):
    """Staff-opened or flag-triggered review that puts a product 'under review' while open."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        CLOSED = "CLOSED", "Closed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="cases")
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN, db_index=True)
    outcome = models.CharField(max_length=500, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "investigation_cases"
        ordering = ["-created_at"]


class ProductFlag(models.Model):
    """A third-party concern about a product. Flags never change a product's status by themselves (that would let
    anyone freeze a stranger's sale); staff review them and may open an InvestigationCase."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACTIONED = "ACTIONED", "Case opened"
        DISMISSED = "DISMISSED", "Dismissed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey("products.Product", on_delete=models.CASCADE, related_name="flags")
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reason = models.CharField(max_length=1000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    review_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "product_flags"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["product", "reporter"], condition=models.Q(status="OPEN"), name="one_open_flag_per_user")]
