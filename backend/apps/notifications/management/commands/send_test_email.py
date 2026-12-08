import socket
import smtplib

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.notifications.services import send_notice


class Command(BaseCommand):
    help = "Diagnose email delivery: checks the SMTP connection/login, then sends a real test message."

    def add_arguments(self, parser):
        parser.add_argument("to", help="Address that should receive the test email")

    def handle(self, *args, to, **opts):
        self.stdout.write(f"EMAIL_BACKEND = {settings.EMAIL_BACKEND}")
        if "smtp" in settings.EMAIL_BACKEND.lower():
            self.stdout.write(f"SMTP {settings.EMAIL_HOST}:{settings.EMAIL_PORT} tls={settings.EMAIL_USE_TLS} ssl={settings.EMAIL_USE_SSL} user={settings.EMAIL_HOST_USER!r}")
            try:
                cls = smtplib.SMTP_SSL if settings.EMAIL_USE_SSL else smtplib.SMTP
                with cls(settings.EMAIL_HOST, settings.EMAIL_PORT, timeout=settings.EMAIL_TIMEOUT) as s:
                    s.ehlo()
                    if settings.EMAIL_USE_TLS and not settings.EMAIL_USE_SSL:
                        s.starttls(); s.ehlo()
                    self.stdout.write(self.style.SUCCESS("1/2 connected" + (" with encryption" if settings.EMAIL_USE_TLS or settings.EMAIL_USE_SSL else " (UNENCRYPTED)")))
                    s.login(settings.EMAIL_HOST_USER, settings.EMAIL_HOST_PASSWORD)
                    self.stdout.write(self.style.SUCCESS("2/2 login accepted"))
            except smtplib.SMTPAuthenticationError as e:
                raise CommandError(f"Login rejected ({e.smtp_code}). Check EMAIL_HOST_USER (full address) and EMAIL_HOST_PASSWORD.")
            except (socket.timeout, ConnectionRefusedError, socket.gaierror) as e:
                raise CommandError(f"Can't reach the mail server ({e}). Check EMAIL_HOST/PORT and that your host allows outbound SMTP.")
            except smtplib.SMTPException as e:
                raise CommandError(f"SMTP error: {e}")
        ok = send_notice(to, "HAKIO email test", "Email delivery works",
                         ["This is a test message from your HAKIO server.",
                          "If you can read this in your inbox (not spam), SMTP is configured correctly."])
        if not ok:
            raise CommandError("Sending failed. See the EmailDeliveryRecord table / server log for the error.")
        self.stdout.write(self.style.SUCCESS(f"Sent. Check {to}, including spam. Then check SPF/DKIM (see documentation/EMAIL_SMTP.md)."))
