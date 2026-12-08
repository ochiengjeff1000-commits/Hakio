from rest_framework import serializers

from .models import Organization, OrganizationMember, OrganizationVerification


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "legal_name", "trading_name", "org_type", "country", "registration_number", "email", "phone",
                  "address", "website", "verification_status", "created_at"]
        read_only_fields = fields


class OrganizationUpdateSerializer(serializers.ModelSerializer):
    """Legal identity fields (name, type, country, registration number) are not editable here: changing
    them must go through a support/verification review so verified data can't be silently swapped."""

    class Meta:
        model = Organization
        fields = ["trading_name", "phone", "address", "website"]


class MemberSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username")
    name = serializers.CharField(source="user.full_name")
    role = serializers.CharField(source="role.slug")
    role_name = serializers.CharField(source="role.name")

    class Meta:
        model = OrganizationMember
        fields = ["id", "username", "name", "role", "role_name", "job_title", "status", "created_at"]


class VerificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationVerification
        fields = ["id", "status", "submitted_note", "review_note", "created_at", "reviewed_at"]
