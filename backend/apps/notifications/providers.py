"""Email providers. Authentication code only talks to `get_provider()`; swapping cPanel SMTP for a
transactional API (SendGrid, SES, Postmark, Mailgun...) means writing one class and changing the
EMAIL_PROVIDER setting - nothing in authentication has to change."""
from __future__ import annotations

from dataclasses import dataclass, field
from email.mime.image import MIMEImage
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils.module_loading import import_string


@dataclass
class OutgoingEmail:
    to: str
    subject: str
    text: str
    html: str
    from_email: str = ""
    inline_images: dict[str, Path] = field(default_factory=dict)  # content-id -> file


class EmailDeliveryError(Exception):
    pass


class BaseEmailProvider:
    name = "base"

    def send(self, message: OutgoingEmail) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class DjangoMailProvider(BaseEmailProvider):
    """Uses Django's configured EMAIL_BACKEND - SMTP (cPanel) in production, console in development."""

    name = "django-smtp"

    def send(self, message: OutgoingEmail) -> None:
        mail = EmailMultiAlternatives(
            subject=message.subject,
            body=message.text,
            from_email=message.from_email or settings.DEFAULT_FROM_EMAIL,
            to=[message.to],
        )
        mail.attach_alternative(message.html, "text/html")
        if message.inline_images:
            mail.mixed_subtype = "related"
            for cid, path in message.inline_images.items():
                img = MIMEImage(Path(path).read_bytes())
                img.add_header("Content-ID", f"<{cid}>")
                img.add_header("Content-Disposition", "inline", filename=Path(path).name)
                mail.attach(img)
        try:
            mail.send(fail_silently=False)
        except Exception as exc:  # smtplib errors, socket timeouts, auth failures...
            raise EmailDeliveryError(f"{exc.__class__.__name__}: {exc}"[:280]) from exc


def get_provider() -> BaseEmailProvider:
    return import_string(settings.EMAIL_PROVIDER)()
