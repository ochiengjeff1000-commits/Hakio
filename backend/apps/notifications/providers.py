"""Email providers. Authentication code only talks to `get_provider()`; swapping cPanel SMTP for a
transactional API (SendGrid, SES, Postmark, Mailgun...) means writing one class and changing the
EMAIL_PROVIDER setting - nothing in authentication has to change."""
from __future__ import annotations

import re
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
        if settings.EMAIL_BACKEND.endswith("console.EmailBackend"):
            # Keep development OTPs easy to find in the visible runserver window without dumping the
            # full HTML email and inline logo. Production SMTP/Resend never enters this branch.
            code = re.search(r"(?<!\d)\d{6}(?!\d)", message.text)
            bar = "=" * 64
            if code:
                print(f"\n{bar}\n DEV EMAIL CODE (not sent)\n To: {message.to}\n Subject: {message.subject}\n Code: {code.group(0)}\n{bar}\n", flush=True)
            else:
                print(f"\n{bar}\n DEV EMAIL (not really sent)  To: {message.to}\n Subject: {message.subject}\n{bar}\n{message.text.strip()}\n{bar}\n", flush=True)
            return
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


class ResendEmailProvider(BaseEmailProvider):
    """Sends email through the Resend HTTP API."""

    name = "resend"

    API_URL = "https://api.resend.com/emails"

    def send(self, message: OutgoingEmail) -> None:
        import base64
        import json
        import mimetypes
        import urllib.error
        import urllib.request

        api_key = getattr(settings, "RESEND_API_KEY", "")
        if not api_key:
            raise EmailDeliveryError("RESEND_API_KEY is not configured")

        payload = {
            "from": message.from_email or settings.DEFAULT_FROM_EMAIL,
            "to": [message.to],
            "subject": message.subject,
            "text": message.text,
            "html": message.html,
        }

        if message.inline_images:
            attachments = []

            for cid, path in message.inline_images.items():
                file_path = Path(path)
                if not file_path.is_file():
                    raise EmailDeliveryError(
                        f"Inline image not found: {file_path.name}"
                    )

                content_type = (
                    mimetypes.guess_type(file_path.name)[0]
                    or "application/octet-stream"
                )

                attachments.append({
                    "filename": file_path.name,
                    "content": base64.b64encode(
                        file_path.read_bytes()
                    ).decode("ascii"),
                    "content_type": content_type,
                    "content_id": cid,
                })

            payload["attachments"] = attachments

        request = urllib.request.Request(
            self.API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
    		"Content-Type": "application/json",
    		"Accept": "application/json",
    		"User-Agent": "HAKIO-Mailer/1.0",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request,
                timeout=getattr(settings, "EMAIL_TIMEOUT", 15),
            ) as response:
                if response.status not in (200, 201):
                    raise EmailDeliveryError(
                        f"Resend returned HTTP {response.status}"
                    )

        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise EmailDeliveryError(
                f"Resend HTTP {exc.code}: {detail[:200]}"
            ) from exc

        except urllib.error.URLError as exc:
            raise EmailDeliveryError(
                f"Resend connection failed: {exc.reason}"
            ) from exc

        except TimeoutError as exc:
            raise EmailDeliveryError("Resend request timed out") from exc



def get_provider() -> BaseEmailProvider:
    return import_string(settings.EMAIL_PROVIDER)()
