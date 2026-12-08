import logging
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.access.models import Role
from apps.access.services import grant_role
from apps.audit.services import audit, security_event
from apps.authentication.services import issue_otp
from apps.common.exceptions import ApiError
from apps.common.utils import get_client_ip
from apps.notifications.models import NotificationPreference
from apps.notifications.services import notify, send_notice
from apps.organizations.models import Organization, OrganizationMember
from apps.organizations.services import create_organization
from apps.verification.models import IdentityVerification

from .models import AccountStatus, AccountType, UserConsent, UserProfile

logger = logging.getLogger(__name__)
User = get_user_model()


@dataclass
class RegistrationOutcome:
    email: str
    delivered: bool


def _discard_pending(user) -> None:
    """A never-verified account that is re-registered is replaced, not reused. This stops a stranger
    from pre-registering someone else's email with a password they know (pre-hijacking)."""
    for org in Organization.objects.filter(created_by=user):
        if not org.members.exclude(user=user).exists():
            org.delete()
    user.delete()


def _tell_existing_owner(user) -> None:
    key = f"reg-notice:{user.pk}"
    if cache.add(key, 1, timeout=3600):  # at most one notice per hour: no mail-bombing via the form
        send_notice(
            user.email, "Someone tried to register with your email - HAKIO", "A sign-up used your email address",
            ["Someone just tried to create a HAKIO account with this email address, but you already have one.",
             "If it was you, sign in or use 'Forgot password'. If not, you can ignore this email: nothing changed."],
            user=user, button=("Go to sign in", f"{settings.FRONTEND_URL}/login"))


def _record_consents(user, request, docs):
    ip = get_client_ip(request)
    UserConsent.objects.bulk_create(
        [UserConsent(user=user, document=d, version=settings.LEGAL_VERSIONS[d], ip_address=ip) for d in docs])


def _prepare_email(email: str):
    """Returns True when the caller may continue creating a new account; False if the address belongs
    to an established account (owner notified, caller must answer exactly as for a new sign-up)."""
    existing = User.objects.filter(email__iexact=email).first()
    if existing is None:
        return True
    if existing.status == AccountStatus.PENDING_EMAIL_VERIFICATION and not existing.email_verified_at:
        with transaction.atomic():
            _discard_pending(existing)
        return True
    _tell_existing_owner(existing)
    return False


def _finish(user, request) -> RegistrationOutcome:
    result = issue_otp(user, user.email, "REGISTRATION", request)
    return RegistrationOutcome(email=user.email, delivered=result.status in ("sent", "cooldown"))


@transaction.atomic
def _create_base_user(d, account_type, request):
    user = User.objects.create_user(
        email=d["email"], username=d["username"], password=d["password"], first_name=d["first_name"],
        last_name=d["last_name"], account_type=account_type)
    return user


def register_individual(d, request, photo=None) -> RegistrationOutcome:
    if not _prepare_email(d["email"]):
        return RegistrationOutcome(email=d["email"], delivered=True)
    with transaction.atomic():
        user = _create_base_user(d, AccountType.INDIVIDUAL, request)
        profile = UserProfile.objects.create(user=user, country=d["country"], phone=d.get("phone", ""),
                                             preferred_language=d.get("preferred_language") or "en")
        if photo:
            profile.photo.save(photo.name, photo, save=True)
        NotificationPreference.objects.create(user=user)
        IdentityVerification.objects.create(user=user)
        grant_role(user, Role.objects.get(slug="consumer"))
        _record_consents(user, request, ["TERMS", "PRIVACY"])
        audit(user, "account.registered", user, request, account_type="INDIVIDUAL")
    return _finish(user, request)


def register_business(d, request) -> RegistrationOutcome:
    if not _prepare_email(d["email"]):
        return RegistrationOutcome(email=d["email"], delivered=True)
    with transaction.atomic():
        user = _create_base_user(d, AccountType.BUSINESS, request)
        UserProfile.objects.create(user=user, country=d["country"], phone=d["phone"],
                                   preferred_language=d.get("preferred_language") or "en")
        NotificationPreference.objects.create(user=user)
        IdentityVerification.objects.create(user=user)
        org = create_organization(user, d["organization"], d["position"])
        _record_consents(user, request, ["TERMS", "PRIVACY", "ORGANIZATION_TERMS"])
        audit(user, "account.registered", user, request, account_type="BUSINESS", organization=str(org.pk))
    return _finish(user, request)


def activate_after_verification(user, request) -> None:
    user.email_verified_at = timezone.now()
    user.status = AccountStatus.ACTIVE
    user.status_changed_at = timezone.now()
    user.save(update_fields=["email_verified_at", "status", "status_changed_at"])
    security_event(user, "email_verified", request)
    audit(user, "account.email_verified", user, request)
    notify(user, "account", "Welcome to HAKIO", "Your email is confirmed. Your account is ready.")


def change_status(target, new_status, actor, reason, request=None, self_service=False):
    """Single choke point for status changes: records audit, revokes sessions, notifies the user."""
    from apps.authentication.services import revoke_user_sessions

    old = target.status
    if old == new_status:
        return target
    target.status, target.status_reason = new_status, reason[:300]
    target.status_changed_at = timezone.now()
    target.deactivated_by_self = bool(self_service and new_status == AccountStatus.DEACTIVATED)
    target.save(update_fields=["status", "status_reason", "status_changed_at", "deactivated_by_self"])
    audit(actor, "account.status_changed", target, request, old=old, new=new_status, reason=reason)
    security_event(target, "account_status_changed", request, old=old, new=new_status)
    if new_status in (AccountStatus.SUSPENDED, AccountStatus.DEACTIVATED):
        revoke_user_sessions(target, reason=f"status_{new_status.lower()}")
    if new_status == AccountStatus.SUSPENDED:
        send_notice(target.email, "Your HAKIO account has been suspended", "Account suspended",
                    ["Your HAKIO account has been suspended and you can't sign in for now.",
                     "If you think this is a mistake, contact HAKIO support."], user=target)
    elif new_status == AccountStatus.ACTIVE and old in (AccountStatus.SUSPENDED, AccountStatus.UNDER_REVIEW):
        send_notice(target.email, "Your HAKIO account is active again", "Account restored",
                    ["Your account is active again. You can sign in as usual."], user=target)
    return target


def ensure_may_proceed(user):
    if user.status == AccountStatus.SUSPENDED:
        raise ApiError("account_suspended", "This account is suspended. Contact HAKIO support.", 403)
    if user.status == AccountStatus.DEACTIVATED:
        raise ApiError("account_deactivated", "This account is deactivated.", 403,
                       {"can_recover": user.deactivated_by_self})
