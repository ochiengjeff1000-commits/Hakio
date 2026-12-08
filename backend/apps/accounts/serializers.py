from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.common.countries import COUNTRY_CODES, LANGUAGE_CODES
from apps.common.validators import process_profile_photo, validate_phone, validate_username
from apps.organizations.models import REGISTRATION_NUMBER_OPTIONAL, Organization, OrganizationType

from .models import PrivacyRequest, UserProfile

User = get_user_model()
GENERIC_PASSWORD_ERR = "Password doesn't meet the requirements."


def _username_field():
    return serializers.CharField(max_length=30)


class PasswordMixin(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    def check_passwords(self, attrs, user_attrs: dict):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords don't match."})
        try:
            validate_password(attrs["password"], user=User(**user_attrs))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})


class BaseRegistrationSerializer(PasswordMixin):
    username = _username_field()
    email = serializers.EmailField(max_length=254)
    preferred_language = serializers.CharField(required=False, allow_blank=True, max_length=6)

    def validate_username(self, value):
        try:
            value = validate_username(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        clash = User.objects.filter(username__iexact=value)
        # a username held only by a *pending* account for the same email is replaced during registration
        email = (self.initial_data.get("email") or "").strip().lower()
        clash = clash.exclude(email__iexact=email, email_verified_at__isnull=True)
        if clash.exists():
            raise serializers.ValidationError("This username is taken.")
        return value

    def validate_email(self, value):
        return value.strip().lower()

    def validate_preferred_language(self, value):
        if value and value not in LANGUAGE_CODES:
            raise serializers.ValidationError("Choose a supported language.")
        return value


class IndividualRegistrationSerializer(BaseRegistrationSerializer):
    first_name = serializers.CharField(max_length=80)
    last_name = serializers.CharField(max_length=80)
    country = serializers.CharField(max_length=2)
    phone = serializers.CharField(required=False, allow_blank=True, max_length=24)
    photo = serializers.ImageField(required=False, allow_null=True)
    accept_terms = serializers.BooleanField()
    accept_privacy = serializers.BooleanField()

    def validate_country(self, value):
        value = value.upper()
        if value not in COUNTRY_CODES:
            raise serializers.ValidationError("Choose your country of residence.")
        return value

    def validate_phone(self, value):
        try:
            return validate_phone(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))

    def validate_photo(self, value):
        if not value:
            return None
        try:
            return process_profile_photo(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))

    def validate_accept_terms(self, v):
        if not v:
            raise serializers.ValidationError("You must accept the Terms of Service.")
        return v

    def validate_accept_privacy(self, v):
        if not v:
            raise serializers.ValidationError("You must accept the Privacy Policy.")
        return v

    def validate(self, attrs):
        self.check_passwords(attrs, dict(username=attrs["username"], email=attrs["email"],
                                         first_name=attrs["first_name"], last_name=attrs["last_name"]))
        return attrs


class BusinessRegistrationSerializer(BaseRegistrationSerializer):
    legal_name = serializers.CharField(max_length=200)
    trading_name = serializers.CharField(required=False, allow_blank=True, max_length=200)
    org_type = serializers.ChoiceField(choices=OrganizationType.choices)
    country = serializers.CharField(max_length=2)
    registration_number = serializers.CharField(required=False, allow_blank=True, max_length=80)
    phone = serializers.CharField(max_length=24)
    address = serializers.CharField(max_length=500)
    website = serializers.URLField(required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=80)
    last_name = serializers.CharField(max_length=80)
    position = serializers.CharField(max_length=120)
    accept_terms = serializers.BooleanField()
    accept_privacy = serializers.BooleanField()

    validate_country = IndividualRegistrationSerializer.validate_country
    validate_phone = IndividualRegistrationSerializer.validate_phone
    validate_accept_terms = IndividualRegistrationSerializer.validate_accept_terms
    validate_accept_privacy = IndividualRegistrationSerializer.validate_accept_privacy

    def validate(self, attrs):
        if attrs["org_type"] not in REGISTRATION_NUMBER_OPTIONAL and not attrs.get("registration_number", "").strip():
            raise serializers.ValidationError(
                {"registration_number": "A business registration number is required for this organization type."})
        number = attrs.get("registration_number", "").strip()
        if number and Organization.objects.filter(country=attrs["country"], registration_number__iexact=number).exists():
            raise serializers.ValidationError({"registration_number": "This registration number is already linked to an "
                                               "organization on HAKIO. Contact support if you think this is a mistake."})
        self.check_passwords(attrs, dict(username=attrs["username"], email=attrs["email"],
                                         first_name=attrs["first_name"], last_name=attrs["last_name"]))
        attrs["organization"] = dict(
            legal_name=attrs["legal_name"].strip(), trading_name=attrs.get("trading_name", "").strip(),
            org_type=attrs["org_type"], country=attrs["country"], registration_number=number,
            email=attrs["email"], phone=attrs["phone"], address=attrs["address"].strip(),
            website=attrs.get("website", ""))
        return attrs


class ProfileSerializer(serializers.ModelSerializer):
    photo_url = serializers.SerializerMethodField()
    phone_verified = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = ["country", "phone", "phone_verified", "preferred_language", "photo_url"]

    def get_photo_url(self, obj):
        return obj.photo.url if obj.photo else None

    def get_phone_verified(self, obj):
        return obj.phone_verified_at is not None


class ProfileUpdateSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=80, required=False)
    last_name = serializers.CharField(max_length=80, required=False)
    country = serializers.CharField(max_length=2, required=False)
    phone = serializers.CharField(max_length=24, required=False, allow_blank=True)
    preferred_language = serializers.CharField(max_length=6, required=False)
    photo = serializers.ImageField(required=False, allow_null=True)
    remove_photo = serializers.BooleanField(required=False)

    validate_country = IndividualRegistrationSerializer.validate_country
    validate_phone = IndividualRegistrationSerializer.validate_phone
    validate_photo = IndividualRegistrationSerializer.validate_photo
    validate_preferred_language = BaseRegistrationSerializer.validate_preferred_language


class PasswordChangeSerializer(PasswordMixin):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        u = self.context["request"].user
        if not u.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Current password is incorrect."})
        if attrs["current_password"] == attrs["password"]:
            raise serializers.ValidationError({"password": "Choose a password you haven't used here before."})
        self.check_passwords(attrs, dict(username=u.username, email=u.email, first_name=u.first_name, last_name=u.last_name))
        return attrs


class PrivacyRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrivacyRequest
        fields = ["id", "kind", "status", "details", "created_at", "resolved_at"]
        read_only_fields = ["id", "status", "created_at", "resolved_at"]
