import uuid

from django.conf import settings
from django.db import models

from apps.common.storage import private_storage
from django.db.models.functions import Lower


class OrganizationType(models.TextChoices):
    MANUFACTURER = "MANUFACTURER", "Manufacturer"
    RETAILER = "RETAILER", "Retailer"
    DISTRIBUTOR = "DISTRIBUTOR", "Distributor"
    IMPORTER = "IMPORTER", "Importer"
    REPAIR_CENTRE = "REPAIR_CENTRE", "Repair Centre"
    EDUCATIONAL = "EDUCATIONAL", "Educational Institution"
    GOVERNMENT = "GOVERNMENT", "Government or Public Institution"
    PRIVATE_COMPANY = "PRIVATE_COMPANY", "Private Company"
    OTHER = "OTHER", "Other Organization"


REGISTRATION_NUMBER_OPTIONAL = {OrganizationType.EDUCATIONAL, OrganizationType.GOVERNMENT, OrganizationType.OTHER}


class VerificationStatus(models.TextChoices):
    NOT_STARTED = "NOT_STARTED", "Not started"
    PENDING = "PENDING", "Pending"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    VERIFIED = "VERIFIED", "Verified"
    REJECTED = "REJECTED", "Rejected"
    EXPIRED = "EXPIRED", "Expired"


class Organization(models.Model):
    """Registering an organization never implies it is verified. See OrganizationVerification."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    legal_name = models.CharField(max_length=200)
    trading_name = models.CharField(max_length=200, blank=True)
    org_type = models.CharField(max_length=20, choices=OrganizationType.choices)
    country = models.CharField(max_length=2)
    registration_number = models.CharField(max_length=80, blank=True)
    email = models.EmailField()
    phone = models.CharField(max_length=24)
    address = models.TextField(max_length=500)
    website = models.URLField(blank=True)
    verification_status = models.CharField(max_length=14, choices=VerificationStatus.choices,
                                           default=VerificationStatus.NOT_STARTED, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "organizations"
        constraints = [
            models.UniqueConstraint(Lower("registration_number"), "country",
                                    condition=~models.Q(registration_number=""),
                                    name="org_registration_number_per_country_unique"),
        ]

    def __str__(self):
        return self.legal_name


class OrganizationRole(models.Model):
    """Org-scoped roles. organization=None marks the system roles shared by every organization."""

    slug = models.SlugField(max_length=40)
    name = models.CharField(max_length=80)
    organization = models.ForeignKey(Organization, null=True, blank=True, on_delete=models.CASCADE, related_name="roles")
    rank = models.PositiveSmallIntegerField(default=1)
    permissions = models.JSONField(default=list)
    is_system = models.BooleanField(default=False)

    class Meta:
        db_table = "organization_roles"
        constraints = [models.UniqueConstraint(fields=["slug", "organization"], name="org_role_slug_per_org")]


class OrganizationMember(models.Model):
    class Status(models.TextChoices):
        INVITED = "INVITED", "Invited"
        ACTIVE = "ACTIVE", "Active"
        DECLINED = "DECLINED", "Declined"
        REMOVED = "REMOVED", "Removed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    role = models.ForeignKey(OrganizationRole, on_delete=models.PROTECT, related_name="members")
    job_title = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.INVITED)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "organization_members"
        constraints = [models.UniqueConstraint(fields=["organization", "user"], name="org_member_unique")]
        indexes = [models.Index(fields=["user", "status"])]


class OrganizationVerification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="verifications")
    status = models.CharField(max_length=14, choices=VerificationStatus.choices, default=VerificationStatus.PENDING)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    submitted_note = models.CharField(max_length=500, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    review_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "organization_verifications"
        ordering = ["-created_at"]


class OrganizationDocument(models.Model):
    """Reserved for the document-evidence workflow (upload endpoints are not part of this release)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=60)
    file = models.FileField(upload_to="org_documents", storage=private_storage)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "organization_documents"
