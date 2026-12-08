from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import AccountStatus
from apps.accounts.payloads import build_me
from apps.accounts.serializers import BusinessRegistrationSerializer, IndividualRegistrationSerializer
from apps.accounts.services import (activate_after_verification, change_status, ensure_may_proceed,
                                    register_business, register_individual)
from apps.audit.services import security_event
from apps.common.exceptions import ApiError
from apps.common.throttles import EmailBodyThrottle
from apps.notifications.services import security_alert

from . import services
from .models import EmailOTP, UserSession
from .serializers import (EmailCodeSerializer, EmailSerializer, LoginSerializer, PasswordResetConfirmSerializer,
                          validate_new_password)

User = get_user_model()
GENERIC_SENT = "If that address can receive a code, we've sent one."


def _require_client_header(request):
    """CSRF defence for cookie-authenticated endpoints: browsers can't add custom headers cross-site
    without our CORS policy allowing it, and our policy only allows the HAKIO frontend origin."""
    if request.headers.get("X-HAKIO-Client") != "web":
        raise ApiError("csrf_check_failed", "Missing client header.", 403)


def _set_cookie(response, refresh: str):
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME, refresh, max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True, secure=settings.REFRESH_COOKIE_SECURE, samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH, domain=settings.REFRESH_COOKIE_DOMAIN)


def _clear_cookie(response):
    response.delete_cookie(settings.REFRESH_COOKIE_NAME, path=settings.REFRESH_COOKIE_PATH,
                           domain=settings.REFRESH_COOKIE_DOMAIN, samesite=settings.REFRESH_COOKIE_SAMESITE)


def _auth_response(user, access, refresh, http_status=200):
    resp = Response({"access": access, "expires_in": int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()),
                     "user": build_me(user)}, status=http_status)
    _set_cookie(resp, refresh)
    return resp


class _Public(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []


def _registration_response(outcome):
    if not outcome.delivered:
        raise ApiError("email_delivery_failed",
                       "Your account was created but we couldn't send the verification email. Use 'Resend code' in a moment.",
                       503, {"email": outcome.email})
    return Response({"status": "verification_required", "email": outcome.email,
                     "cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS,
                     "expires_in_minutes": settings.OTP_TTL_MINUTES}, status=status.HTTP_202_ACCEPTED)


class RegisterIndividualView(_Public):
    throttle_scope = "register"
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    @extend_schema(request=IndividualRegistrationSerializer, responses=dict)
    def post(self, request):
        s = IndividualRegistrationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        return _registration_response(register_individual(d, request, photo=d.pop("photo", None)))


class RegisterBusinessView(_Public):
    throttle_scope = "register"

    @extend_schema(request=BusinessRegistrationSerializer, responses=dict)
    def post(self, request):
        s = BusinessRegistrationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return _registration_response(register_business(dict(s.validated_data), request))


class VerifyEmailView(_Public):
    throttle_classes = [ScopedRateThrottle, EmailBodyThrottle]
    throttle_scope = "otp_verify"

    @extend_schema(request=EmailCodeSerializer, responses=dict)
    def post(self, request):
        s = EmailCodeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        otp = services.verify_otp(s.validated_data["email"], EmailOTP.Purpose.REGISTRATION, s.validated_data["code"])
        user = otp.user
        if user.status != AccountStatus.PENDING_EMAIL_VERIFICATION:
            raise ApiError("invalid_code", "That code isn't correct. Check the email and try again.")
        activate_after_verification(user, request)
        access, refresh, _ = services.start_session(user, request)
        security_event(user, "login_success", request, via="email_verification")
        return _auth_response(user, access, refresh)


class ResendOTPView(_Public):
    throttle_classes = [ScopedRateThrottle, EmailBodyThrottle]
    throttle_scope = "otp_resend"

    @extend_schema(request=EmailSerializer, responses=dict)
    def post(self, request):
        s = EmailSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        email = s.validated_data["email"]
        user = User.objects.filter(email__iexact=email, status=AccountStatus.PENDING_EMAIL_VERIFICATION).first()
        if user:
            result = services.issue_otp(user, email, EmailOTP.Purpose.REGISTRATION, request)
            if result.status == "failed":
                raise ApiError("email_delivery_failed", "We couldn't send the email. Try again in a moment.", 503)
        return Response({"detail": GENERIC_SENT, "cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS},
                        status=status.HTTP_202_ACCEPTED)


class LoginView(_Public):
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses=dict)
    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = services.authenticate_credentials(s.validated_data["identifier"], s.validated_data["password"], request)
        identifier = s.validated_data["identifier"].strip().lower()
        if user.status == AccountStatus.PENDING_EMAIL_VERIFICATION:
            services.issue_otp(user, user.email, EmailOTP.Purpose.REGISTRATION, request)
            raise ApiError("email_not_verified", "Confirm your email to continue. We've sent a new code.", 403,
                           {"email": user.email})
        try:
            ensure_may_proceed(user)
        except ApiError:
            services.record_attempt(identifier, user, request, False, f"status_{user.status.lower()}")
            security_event(user, "login_blocked", request, status=user.status)
            raise
        services.record_attempt(identifier, user, request, True)
        access, refresh, session = services.start_session(user, request)
        security_event(user, "login_success", request, session_id=str(session.id))
        return _auth_response(user, access, refresh)


class RefreshView(_Public):
    throttle_scope = "login"

    @extend_schema(request=None, responses=dict)
    def post(self, request):
        _require_client_header(request)
        token = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if not token:
            raise ApiError("invalid_refresh", "Not signed in.", 401)
        try:
            access, refresh, session = services.rotate_session(token, request)
        except ApiError as exc:
            resp = Response({"error": {"code": exc.code, "message": exc.message, "details": {}}}, status=exc.status_code)
            if exc.code != "refresh_race":
                _clear_cookie(resp)
            return resp
        return _auth_response(session.user, access, refresh)


class LogoutView(_Public):
    @extend_schema(request=None, responses=dict)
    def post(self, request):
        _require_client_header(request)
        token = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        if token:
            try:
                sid = RefreshToken(token)["sid"]
                session = UserSession.objects.filter(id=sid).select_related("user").first()
                if session:
                    services.revoke_session(session, "logout")
                    security_event(session.user, "logout", request)
            except (TokenError, KeyError):
                pass
        resp = Response({"detail": "Signed out."})
        _clear_cookie(resp)
        return resp


class PasswordResetRequestView(_Public):
    throttle_classes = [ScopedRateThrottle, EmailBodyThrottle]
    throttle_scope = "password_reset"

    @extend_schema(request=EmailSerializer, responses=dict)
    def post(self, request):
        s = EmailSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=s.validated_data["email"], email_verified_at__isnull=False).exclude(
            status__in=[AccountStatus.PENDING_EMAIL_VERIFICATION, AccountStatus.DEACTIVATED]).first()
        if user:
            services.issue_otp(user, user.email, EmailOTP.Purpose.PASSWORD_RESET, request)  # failures stay silent
        return Response({"detail": GENERIC_SENT, "cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS},
                        status=status.HTTP_202_ACCEPTED)


class PasswordResetVerifyView(_Public):
    throttle_classes = [ScopedRateThrottle, EmailBodyThrottle]
    throttle_scope = "otp_verify"

    @extend_schema(request=EmailCodeSerializer, responses=dict)
    def post(self, request):
        s = EmailCodeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        otp = services.verify_otp(s.validated_data["email"], EmailOTP.Purpose.PASSWORD_RESET, s.validated_data["code"])
        return Response({"reset_token": services.create_reset_token(otp.user),
                         "expires_in_minutes": settings.PASSWORD_RESET_TOKEN_MINUTES})


class PasswordResetConfirmView(_Public):
    throttle_scope = "password_reset"

    @extend_schema(request=PasswordResetConfirmSerializer, responses=dict)
    def post(self, request):
        s = PasswordResetConfirmSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        # validate the password against the token's owner *before* spending the single-use token
        from .models import PasswordResetToken
        import hashlib
        row = PasswordResetToken.objects.select_related("user").filter(
            token_hash=hashlib.sha256(s.validated_data["reset_token"].encode()).hexdigest(),
            used_at__isnull=True, expires_at__gt=timezone.now()).first()
        if not row:
            raise ApiError("invalid_reset_token", "This reset session has expired. Start again.")
        validate_new_password(s.validated_data["password"], row.user)
        user = services.consume_reset_token(s.validated_data["reset_token"])
        user.set_password(s.validated_data["password"])
        user.save(update_fields=["password"])
        services.revoke_user_sessions(user, reason="password_reset")
        security_event(user, "password_reset", request)
        security_alert(user, "Your password was reset", "Your HAKIO password was reset using an email code. "
                       "All devices were signed out.")
        return Response({"detail": "Password updated. Sign in with your new password."})


class RecoverRequestView(_Public):
    throttle_classes = [ScopedRateThrottle, EmailBodyThrottle]
    throttle_scope = "otp_resend"

    @extend_schema(request=EmailSerializer, responses=dict)
    def post(self, request):
        s = EmailSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=s.validated_data["email"], status=AccountStatus.DEACTIVATED,
                                   deactivated_by_self=True).first()
        if user:
            services.issue_otp(user, user.email, EmailOTP.Purpose.ACCOUNT_RECOVERY, request)
        return Response({"detail": GENERIC_SENT, "cooldown_seconds": settings.OTP_RESEND_COOLDOWN_SECONDS},
                        status=status.HTTP_202_ACCEPTED)


class RecoverConfirmView(_Public):
    throttle_classes = [ScopedRateThrottle, EmailBodyThrottle]
    throttle_scope = "otp_verify"

    @extend_schema(request=EmailCodeSerializer, responses=dict)
    def post(self, request):
        s = EmailCodeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        otp = services.verify_otp(s.validated_data["email"], EmailOTP.Purpose.ACCOUNT_RECOVERY, s.validated_data["code"])
        user = otp.user
        if user.status != AccountStatus.DEACTIVATED or not user.deactivated_by_self:
            raise ApiError("invalid_code", "That code isn't correct. Check the email and try again.")
        change_status(user, AccountStatus.ACTIVE, user, "Recovered by account holder", request)
        return Response({"detail": "Account reactivated. You can sign in now."})


class SessionListView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        rows = UserSession.objects.filter(user=request.user, revoked_at__isnull=True, expires_at__gt=timezone.now())
        return Response([{"id": str(s.id), "device": s.device, "ip": s.ip_address, "created_at": s.created_at,
                          "last_used_at": s.last_used_at, "current": s.id == request.session_id} for s in rows])


class SessionRevokeView(APIView):
    @extend_schema(responses=dict)
    def delete(self, request, session_id):
        session = UserSession.objects.filter(id=session_id, user=request.user, revoked_at__isnull=True).first()
        if not session:
            raise ApiError("not_found", "Session not found.", 404)
        services.revoke_session(session, "revoked_by_user")
        security_event(request.user, "session_revoked", request, session_id=str(session.id))
        return Response(status=204)


class SessionRevokeOthersView(APIView):
    @extend_schema(request=None, responses=dict)
    def post(self, request):
        n = services.revoke_user_sessions(request.user, except_session_id=request.session_id, reason="revoked_by_user")
        security_event(request.user, "other_sessions_revoked", request, count=n)
        return Response({"revoked": n})
