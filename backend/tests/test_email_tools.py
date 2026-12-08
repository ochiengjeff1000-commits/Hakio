import pytest
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from unittest import mock

from apps.notifications.models import EmailDeliveryRecord
from apps.notifications.providers import EmailDeliveryError

pytestmark = pytest.mark.django_db


def test_send_test_email_command_delivers_branded_message_with_logo():
    call_command("send_test_email", "ops@example.com")
    m = mail.outbox[0]
    assert m.to == ["ops@example.com"] and "cid:hakio-logo" in m.alternatives[0][0]
    assert any('<hakio-logo>' == a.get("Content-ID") for a in m.attachments)
    assert EmailDeliveryRecord.objects.get().status == "SENT"


def test_send_test_email_command_reports_failure():
    with mock.patch("apps.notifications.providers.DjangoMailProvider.send", side_effect=EmailDeliveryError("boom")):
        with pytest.raises(CommandError):
            call_command("send_test_email", "ops@example.com")
