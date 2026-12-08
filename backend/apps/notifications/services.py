import logging
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string

from .email_i18n import RTL, strings_for
from .models import EmailDeliveryRecord, Notification
from .providers import EmailDeliveryError, OutgoingEmail, get_provider

logger = logging.getLogger(__name__)
LOGO_PATH = Path(__file__).parent / "static_assets" / "hakio-logo-email.png"

PURPOSE_COPY = {
    "REGISTRATION": ("Confirm your email address", "Use this code to finish creating your HAKIO account."),
    "PASSWORD_RESET": ("Reset your password", "Use this code to reset your HAKIO password."),
    "EMAIL_CHANGE": ("Confirm your new email address", "Use this code to confirm your new HAKIO email address."),
    "ACCOUNT_RECOVERY": ("Recover your account", "Use this code to reactivate your HAKIO account."),
}


def _send(to_email, template, subject, context, user=None) -> bool:
    ctx = {"site_name": settings.SITE_NAME, "frontend_url": settings.FRONTEND_URL, **context}
    text = render_to_string(f"emails/{template}.txt", ctx)
    html = render_to_string(f"emails/{template}.html", ctx)
    provider = get_provider()
    message = OutgoingEmail(to=to_email, subject=subject, text=text, html=html, inline_images={"hakio-logo": LOGO_PATH})
    try:
        provider.send(message)
    except EmailDeliveryError as exc:
        # Never log the message body: it may contain a one-time code.
        logger.error("Email delivery failed (template=%s): %s", template, exc)
        EmailDeliveryRecord.objects.create(user=user, to_email=to_email, template=template, subject=subject,
                                           status=EmailDeliveryRecord.Status.FAILED, provider=provider.name,
                                           error=str(exc)[:300])
        return False
    EmailDeliveryRecord.objects.create(user=user, to_email=to_email, template=template, subject=subject,
                                       status=EmailDeliveryRecord.Status.SENT, provider=provider.name)
    return True


def send_otp_email(user, to_email, code, purpose, ttl_minutes) -> bool:
    profile = getattr(user, "profile", None)
    lang = (getattr(profile, "preferred_language", "") or "en")
    st = strings_for(lang)
    title, intro = PURPOSE_COPY[purpose] if lang not in ("sw", "fr", "es", "pt", "ar", "hi") else (st["title"], st["intro"])
    return _send(
        to_email, "otp", st["subject"].format(code=code),
        {"title": title, "intro": intro, "code": code, "ttl_minutes": ttl_minutes, "first_name": getattr(user, "first_name", ""),
         "s": {**st, "expires": st["expires"].format(m=ttl_minutes)}, "lang": lang, "dir": "rtl" if lang in RTL else "ltr", "footer": st["footer"]},
        user=user,
    )


def send_notice(to_email, subject, title, paragraphs, user=None, button=None) -> bool:
    return _send(to_email, "notice", subject, {"title": title, "paragraphs": paragraphs, "button": button}, user=user)


def notify(user, kind, title, body="", email=False, email_paragraphs=None) -> Notification:
    n = Notification.objects.create(user=user, kind=kind, title=title, body=body)
    if email:
        send_notice(user.email, f"{title} - HAKIO", title, email_paragraphs or [body], user=user)
    return n


def security_alert(user, title, body, to_email=None) -> None:
    """In-app notification + email. Security emails are always sent regardless of preferences."""
    Notification.objects.create(user=user, kind="security", title=title, body=body)
    send_notice(
        to_email or user.email, f"Security alert: {title}", title,
        [body, "If this wasn't you, reset your password immediately and contact HAKIO support."],
        user=user,
        button=("Review account security", f"{settings.FRONTEND_URL}/app/security"),
    )
