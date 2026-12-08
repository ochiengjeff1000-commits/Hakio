"""Core authentication services: OTP lifecycle, sessions/tokens, login throttling and lockout."""
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import AccountStatus, LoginAttempt
from apps.audit.services import security_event
from apps.common.exceptions import ApiError
from apps.common.utils import describe_device, get_client_ip, get_user_agent
from apps.notifications.services import send_otp_email

from .models import EmailOTP, PasswordResetToken, UserSession

User = get_user_model()
_DUMMY_HASH = make_password("hakio-timing-equaliser")


# --------------------------------------------------------------------------- OTP
def _hash_code(salt: str, otp_id, email: str, purpose: str, code: str) -> str:
    key = settings.SECRET_KEY.encode() + b"|" + salt.encode()
    msg = f"{otp_id}|{purpose}|{email.lower()}|{code}".encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def generate_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"  # CSPRNG, zero padded


@dataclass
class IssueResult:
    status: str  # sent | cooldown | limited | failed
    otp: EmailOTP | None = None


def issue_otp(user, email: str, purpose: str, request=None) -> IssueResult:
    """Create a fresh OTP (superseding older ones) and email it. The plaintext code only ever
    exists in memory and in the outgoing email."""
    now = timezone.now()
    email = email.strip().lower()
    previous = EmailOTP.objects.filter(user=user, purpose=purpose, email=email).order_by("-created_at").first()
    if previous and previous.status == EmailOTP.Status.ACTIVE and (
        now - previous.created_at < timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
    ):
        return IssueResult("cooldown", previous)
    issued_last_hour = EmailOTP.objects.filter(user=user, purpose=purpose, created_at__gte=now - timedelta(hours=1)).count()
    if issued_last_hour >= settings.OTP_MAX_ISSUES_PER_HOUR:
        return IssueResult("limited", previous)

    code = generate_code()
    with transaction.atomic():
        EmailOTP.objects.filter(user=user, purpose=purpose, status=EmailOTP.Status.ACTIVE).update(
            status=EmailOTP.Status.SUPERSEDED)
        otp = EmailOTP(user=user, email=email, purpose=purpose, salt=secrets.token_hex(8),
                       max_attempts=settings.OTP_MAX_ATTEMPTS, expires_at=now + timedelta(minutes=settings.OTP_TTL_MINUTES),
                       ip_address=get_client_ip(request) if request is not None else None,
                       resend_count=(previous.resend_count + 1) if previous and now - previous.created_at < timedelta(hours=1) else 0)
        otp.save()
        otp.code_hash = _hash_code(otp.salt, otp.id, email, purpose, code)
        otp.save(update_fields=["code_hash"])
    sent = send_otp_email(user, email, code, purpose, settings.OTP_TTL_MINUTES)
    if not sent:
        otp.status = EmailOTP.Status.EXPIRED  # an undelivered code must not block an immediate retry
        otp.save(update_fields=["status"])
        return IssueResult("failed", otp)
    return IssueResult("sent", otp)


def verify_otp(email: str, purpose: str, code: str) -> EmailOTP:
    """Validate a submitted code. All failures raise ApiError with a stable code.

    State changes (attempt counter, lock, expiry) are committed *before* the error is raised: raising
    inside the transaction would roll the counter back and make brute-forcing free."""
    email = (email or "").strip().lower()
    error: ApiError | None = None
    result: EmailOTP | None = None
    with transaction.atomic():
        otp = (EmailOTP.objects.select_for_update().select_related("user")
               .filter(email=email, purpose=purpose).order_by("-created_at").first())
        if otp is None or otp.status in (EmailOTP.Status.USED, EmailOTP.Status.SUPERSEDED):
            error = ApiError("invalid_code", "That code isn't correct. Check the email and try again.")
        elif otp.status == EmailOTP.Status.LOCKED or otp.attempts >= otp.max_attempts:
            error = ApiError("too_many_attempts", "Too many incorrect attempts. Request a new code.", 429)
        elif otp.status == EmailOTP.Status.EXPIRED or otp.expires_at <= timezone.now():
            if otp.status != EmailOTP.Status.EXPIRED:
                otp.status = EmailOTP.Status.EXPIRED
                otp.save(update_fields=["status"])
            error = ApiError("code_expired", "This code has expired. Request a new one.")
        else:
            expected = _hash_code(otp.salt, otp.id, otp.email, otp.purpose, (code or "").strip())
            if hmac.compare_digest(expected, otp.code_hash):
                otp.status = EmailOTP.Status.USED
                otp.used_at = timezone.now()
                otp.save(update_fields=["status", "used_at"])
                result = otp
            else:
                otp.attempts += 1
                if otp.attempts >= otp.max_attempts:
                    otp.status = EmailOTP.Status.LOCKED
                    error = ApiError("too_many_attempts", "Too many incorrect attempts. Request a new code.", 429)
                else:
                    error = ApiError("invalid_code", "That code isn't correct. Check the email and try again.")
                otp.save(update_fields=["attempts", "status"])
    if error:
        raise error
    return result


# ----------------------------------------------------------------- reset tokens
def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def create_reset_token(user) -> str:
    raw = secrets.token_urlsafe(32)
    PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(used_at=timezone.now())
    PasswordResetToken.objects.create(
        user=user, token_hash=_sha256(raw),
        expires_at=timezone.now() + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_MINUTES))
    return raw


def consume_reset_token(raw: str):
    with transaction.atomic():
        tok = (PasswordResetToken.objects.select_for_update().select_related("user")
               .filter(token_hash=_sha256(raw or ""), used_at__isnull=True, expires_at__gt=timezone.now()).first())
        if not tok:
            raise ApiError("invalid_reset_token", "This reset link has expired. Start again.")
        tok.used_at = timezone.now()
        tok.save(update_fields=["used_at"])
        return tok.user


# ------------------------------------------------------------ sessions & tokens
def _new_refresh(user, session_id, expires_at) -> RefreshToken:
    refresh = RefreshToken.for_user(user)
    refresh["sid"] = str(session_id)
    refresh.payload["exp"] = int(expires_at.timestamp())
    return refresh


def start_session(user, request) -> tuple[str, str, UserSession]:
    now = timezone.now()
    ua = get_user_agent(request)
    session = UserSession(user=user, refresh_jti_hash="", device=describe_device(ua), user_agent=ua,
                          ip_address=get_client_ip(request),
                          expires_at=now + settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"])
    session.save()
    refresh = _new_refresh(user, session.id, session.expires_at)
    session.refresh_jti_hash = _sha256(refresh["jti"])
    session.save(update_fields=["refresh_jti_hash"])
    return str(refresh.access_token), str(refresh), session


def rotate_session(refresh_str: str, request) -> tuple[str, str, UserSession]:
    unauth = ApiError("invalid_refresh", "Your session has expired. Please sign in again.", 401)
    try:
        old = RefreshToken(refresh_str)
        sid, jti = old["sid"], old["jti"]
    except (TokenError, KeyError):
        raise unauth
    error: ApiError | None = None
    result = None
    # Errors are raised *after* the transaction commits so that revocations recorded here persist.
    with transaction.atomic():
        session = UserSession.objects.select_for_update().select_related("user").filter(id=sid).first()
        now = timezone.now()
        if not session or session.revoked_at or session.expires_at <= now:
            error = unauth
        elif not hmac.compare_digest(session.refresh_jti_hash, _sha256(jti)):
            recent = bool(session.rotated_at and now - session.rotated_at < timedelta(seconds=5)
                          and session.previous_jti_hash and hmac.compare_digest(session.previous_jti_hash, _sha256(jti)))
            if recent:  # two tabs refreshing at once: reject this call but keep the session
                error = ApiError("refresh_race", "Session refresh already in progress.", 401)
            else:
                # An old, already-rotated token was replayed: assume theft and kill the session.
                session.revoked_at, session.revoked_reason = now, "refresh_reuse"
                session.save(update_fields=["revoked_at", "revoked_reason"])
                security_event(session.user, "refresh_token_reuse_detected", request, session_id=str(session.id))
                error = unauth
        elif session.user.status not in (AccountStatus.ACTIVE, AccountStatus.UNDER_REVIEW):
            session.revoked_at, session.revoked_reason = now, "account_status"
            session.save(update_fields=["revoked_at", "revoked_reason"])
            error = unauth
        else:
            user = session.user
            session.expires_at = now + settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]
            new = _new_refresh(user, session.id, session.expires_at)
            session.previous_jti_hash, session.refresh_jti_hash = session.refresh_jti_hash, _sha256(new["jti"])
            session.rotated_at = session.last_used_at = now
            session.save()
            result = (str(new.access_token), str(new), session)
    if error:
        raise error
    return result


def revoke_session(session: UserSession, reason="logout") -> None:
    if not session.revoked_at:
        session.revoked_at, session.revoked_reason = timezone.now(), reason
        session.save(update_fields=["revoked_at", "revoked_reason"])


def revoke_user_sessions(user, except_session_id=None, reason="revoked") -> int:
    qs = UserSession.objects.filter(user=user, revoked_at__isnull=True)
    if except_session_id:
        qs = qs.exclude(id=except_session_id)
    return qs.update(revoked_at=timezone.now(), revoked_reason=reason)


# ------------------------------------------------------------------------ login
def find_user(identifier: str):
    ident = (identifier or "").strip()
    return User.objects.filter(Q(email__iexact=ident) | Q(username__iexact=ident)).first()


def check_login_allowed(identifier: str, ip: str | None) -> None:
    window = timezone.now() - timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
    by_ident = LoginAttempt.objects.filter(identifier=identifier, success=False, created_at__gte=window).count()
    by_ip = LoginAttempt.objects.filter(ip_address=ip, success=False, created_at__gte=window).count() if ip else 0
    if by_ident >= settings.LOGIN_MAX_FAILURES_PER_IDENTIFIER or by_ip >= settings.LOGIN_MAX_FAILURES_PER_IP:
        raise ApiError("login_locked", f"Too many failed sign-in attempts. Try again in {settings.LOGIN_LOCKOUT_MINUTES} minutes "
                       "or reset your password.", 429, {"retry_after": settings.LOGIN_LOCKOUT_MINUTES * 60})


def record_attempt(identifier, user, request, success, reason=""):
    return LoginAttempt.objects.create(identifier=identifier, user=user, ip_address=get_client_ip(request),
                                       user_agent=get_user_agent(request), success=success, reason=reason)


def authenticate_credentials(identifier: str, password: str, request):
    """Returns the user on correct credentials; always runs one password hash to equalise timing.
    Does NOT check account status - callers decide what each status may do."""
    identifier = (identifier or "").strip().lower()
    ip = get_client_ip(request)
    check_login_allowed(identifier, ip)
    user = find_user(identifier)
    ok = check_password(password or "", user.password if user else _DUMMY_HASH)
    if not (user and ok):
        record_attempt(identifier, user, request, False, "bad_credentials")
        if user:
            security_event(user, "login_failed", request)
        raise ApiError("invalid_credentials", "Incorrect email/username or password.", 401)
    return user
