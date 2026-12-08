from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.permissions import PlatformPermission
from apps.audit.models import SecurityEvent
from apps.audit.services import audit, security_event
from apps.authentication.models import EmailOTP
from apps.authentication.services import issue_otp, revoke_user_sessions, verify_otp
from apps.common.countries import COUNTRIES, LANGUAGES
from apps.common.exceptions import ApiError
from apps.common.permissions import IsActiveAccount
from apps.common.throttles import EmailBodyThrottle
from apps.notifications.models import NotificationPreference
from apps.notifications.services import security_alert, send_notice
from apps.organizations.models import OrganizationType

from .models import AccountStatus, PrivacyRequest, UserConsent
from .payloads import build_me
from .serializers import (PasswordChangeSerializer, PrivacyRequestSerializer, ProfileUpdateSerializer)
from .services import change_status

User = get_user_model()


class MetaOptionsView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(responses=dict)
    def get(self, request):
        return Response({
            "countries": [{"code": c, "name": n} for c, n in COUNTRIES],
            "languages": [{"code": c, "name": n} for c, n in LANGUAGES],
            "organization_types": [{"value": v, "label": l} for v, l in OrganizationType.choices],
            "legal_versions": settings.LEGAL_VERSIONS,
            "otp": {"length": 6, "ttl_minutes": settings.OTP_TTL_MINUTES,
                    "resend_cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS},
        })


class MeView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        return Response(build_me(request.user))


class ProfileView(APIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    @extend_schema(responses=dict)
    def get(self, request):
        return Response(build_me(request.user))

    @extend_schema(request=ProfileUpdateSerializer, responses=dict)
    def patch(self, request):
        s = ProfileUpdateSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        d, user, profile = s.validated_data, request.user, request.user.profile
        with transaction.atomic():
            for f in ("first_name", "last_name"):
                if f in d:
                    setattr(user, f, d[f].strip())
            user.save()
            for f in ("country", "phone", "preferred_language"):
                if f in d:
                    setattr(profile, f, d[f])
            if d.get("remove_photo"):
                profile.photo.delete(save=False)
            if d.get("photo"):
                profile.photo.save(d["photo"].name, d["photo"], save=False)
            profile.save()
        audit(user, "profile.updated", user, request, fields=sorted(d.keys()))
        return Response(build_me(user))


class PasswordChangeView(APIView):
    throttle_scope = "sensitive"

    @extend_schema(request=PasswordChangeSerializer, responses=dict)
    def post(self, request):
        s = PasswordChangeSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        user = request.user
        user.set_password(s.validated_data["password"])
        user.save(update_fields=["password"])
        revoke_user_sessions(user, except_session_id=request.session_id, reason="password_changed")
        security_event(user, "password_changed", request)
        security_alert(user, "Your password was changed", "The password for your HAKIO account was just changed. "
                       "Other devices have been signed out.")
        return Response({"detail": "Password updated. Other devices were signed out."})


class EmailChangeRequestView(APIView):
    throttle_scope = "sensitive"
    permission_classes = [IsActiveAccount]

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        new_email = str(request.data.get("new_email", "")).strip().lower()
        if not request.user.check_password(str(request.data.get("password", ""))):
            raise ApiError("invalid_password", "Your password is incorrect.", 400)
        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError as DjErr
        try:
            validate_email(new_email)
        except DjErr:
            raise ApiError("validation_error", "Enter a valid email address.", 400, {"new_email": ["Enter a valid email address."]})
        if new_email == request.user.email:
            raise ApiError("validation_error", "That is already your email address.", 400,
                           {"new_email": ["That is already your email address."]})
        taken = User.objects.filter(email__iexact=new_email).exclude(pk=request.user.pk).first()
        if taken:
            # Same response as success: we never confirm whether an address is registered.
            if cache.add(f"reg-notice:{taken.pk}", 1, timeout=3600):
                send_notice(taken.email, "Someone tried to use your email on HAKIO", "Email change attempt",
                            ["Another HAKIO account tried to switch to this email address. Nothing changed."], user=taken)
        else:
            result = issue_otp(request.user, new_email, EmailOTP.Purpose.EMAIL_CHANGE, request)
            if result.status == "failed":
                raise ApiError("email_delivery_failed", "We couldn't send the code. Try again shortly.", 503)
        return Response({"detail": "If the address can be used, we've sent a 6-digit code to it.",
                         "new_email": new_email}, status=status.HTTP_202_ACCEPTED)


class EmailChangeConfirmView(APIView):
    throttle_scope = "otp_verify"
    permission_classes = [IsActiveAccount]

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        new_email = str(request.data.get("new_email", "")).strip().lower()
        otp = verify_otp(new_email, EmailOTP.Purpose.EMAIL_CHANGE, str(request.data.get("code", "")))
        if otp.user_id != request.user.id or User.objects.filter(email__iexact=new_email).exclude(pk=request.user.pk).exists():
            raise ApiError("invalid_code", "That code isn't correct. Check the email and try again.")
        old = request.user.email
        request.user.email = new_email
        request.user.email_verified_at = timezone.now()
        request.user.save(update_fields=["email", "email_verified_at"])
        revoke_user_sessions(request.user, except_session_id=request.session_id, reason="email_changed")
        security_event(request.user, "email_changed", request, old=old, new=new_email)
        audit(request.user, "account.email_changed", request.user, request)
        send_notice(old, "Your HAKIO email address was changed", "Email address changed",
                    [f"The email for your HAKIO account was changed to {new_email}.",
                     "If this wasn't you, contact HAKIO support immediately."], user=request.user)
        return Response(build_me(request.user))


class DeactivateView(APIView):
    throttle_scope = "sensitive"

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        if not request.user.check_password(str(request.data.get("password", ""))):
            raise ApiError("invalid_password", "Your password is incorrect.", 400)
        change_status(request.user, AccountStatus.DEACTIVATED, request.user, "Deactivated by account holder",
                      request, self_service=True)
        return Response({"detail": "Your account has been deactivated. You can recover it by email later."})


class SecurityActivityView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        qs = SecurityEvent.objects.filter(user=request.user)[:30]
        return Response([{"id": str(e.id), "type": e.event_type, "ip": e.ip_address, "created_at": e.created_at,
                          "device": e.user_agent[:80]} for e in qs])


class NotificationPreferenceView(APIView):
    FIELDS = ("product_updates", "marketplace_activity", "organization_activity")

    def _payload(self, prefs):
        return {**{f: getattr(prefs, f) for f in self.FIELDS}, "security_emails": True}

    @extend_schema(responses=dict)
    def get(self, request):
        prefs, _ = NotificationPreference.objects.get_or_create(user=request.user)
        return Response(self._payload(prefs))

    @extend_schema(request=dict, responses=dict)
    def patch(self, request):
        prefs, _ = NotificationPreference.objects.get_or_create(user=request.user)
        for f in self.FIELDS:
            if f in request.data:
                setattr(prefs, f, bool(request.data[f]))
        prefs.save()
        return Response(self._payload(prefs))


class ConsentListView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        return Response([{"document": c.document, "version": c.version, "accepted_at": c.accepted_at}
                         for c in UserConsent.objects.filter(user=request.user).order_by("-accepted_at")])


class PrivacyRequestView(APIView):
    @extend_schema(responses=PrivacyRequestSerializer(many=True))
    def get(self, request):
        return Response(PrivacyRequestSerializer(PrivacyRequest.objects.filter(user=request.user), many=True).data)

    @extend_schema(request=PrivacyRequestSerializer, responses=PrivacyRequestSerializer)
    def post(self, request):
        s = PrivacyRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        obj = s.save(user=request.user)
        audit(request.user, "privacy.request_created", obj, request, kind=obj.kind)
        return Response(PrivacyRequestSerializer(obj).data, status=201)


# ---- staff -----------------------------------------------------------------
class AdminUserListView(APIView):
    permission_classes = [PlatformPermission("accounts.view_users")]

    @extend_schema(responses=dict)
    def get(self, request):
        q = request.query_params.get("q", "").strip()
        qs = User.objects.all().order_by("-date_joined")
        if q:
            qs = qs.filter(email__icontains=q) | qs.filter(username__icontains=q)
        return Response([{"id": str(u.id), "email": u.email, "username": u.username, "status": u.status,
                          "account_type": u.account_type, "email_verified": u.email_verified}
                         for u in qs[:50]])


class AdminUserStatusView(APIView):
    permission_classes = [PlatformPermission("accounts.manage_status")]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, user_id):
        target = User.objects.filter(pk=user_id).first()
        if not target:
            raise ApiError("not_found", "User not found.", 404)
        new_status = request.data.get("status")
        reason = str(request.data.get("reason", "")).strip()
        allowed = {AccountStatus.ACTIVE, AccountStatus.SUSPENDED, AccountStatus.UNDER_REVIEW, AccountStatus.DEACTIVATED}
        if new_status not in allowed:
            raise ApiError("validation_error", "Choose a valid status.", 400)
        if not reason:
            raise ApiError("validation_error", "A reason is required for status changes.", 400, {"reason": ["Required."]})
        if target.pk == request.user.pk:
            raise ApiError("forbidden", "You can't change your own account status.", 403)
        if (target.is_superuser or target.is_staff) and not request.user.is_superuser:
            raise ApiError("forbidden", "Only a superuser can change a staff account.", 403)
        if target.status == AccountStatus.PENDING_EMAIL_VERIFICATION and new_status == AccountStatus.ACTIVE:
            raise ApiError("validation_error", "This account hasn't verified its email yet.", 400)
        change_status(target, new_status, request.user, reason, request)
        return Response({"id": str(target.id), "status": target.status})
