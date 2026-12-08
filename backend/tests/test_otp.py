import logging
from datetime import timedelta
from unittest import mock

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import AccountStatus
from apps.authentication import services
from apps.authentication.models import EmailOTP
from apps.notifications.models import EmailDeliveryRecord
from apps.notifications.providers import EmailDeliveryError

from .conftest import BASE, individual_payload, last_code

pytestmark = pytest.mark.django_db
REG, VERIFY, RESEND = f"{BASE}/auth/register/individual/", f"{BASE}/auth/verify-email/", f"{BASE}/auth/resend-otp/"
EMAIL = "amina@example.com"


def register(client, **over):
    return client.post(REG, individual_payload(**over), format="json")


def verify(client, code, email=EMAIL):
    return client.post(VERIFY, {"email": email, "code": code}, format="json")


def wrong_code(real):
    return "000000" if real != "000000" else "111111"


def test_generated_codes_are_six_digits_from_secrets_module():
    assert all(len(services.generate_code()) == 6 and services.generate_code().isdigit() for _ in range(50))
    with mock.patch("apps.authentication.services.secrets.randbelow", return_value=42) as rb:
        assert services.generate_code() == "000042"
        rb.assert_called_once_with(10**6)


def test_only_a_hash_is_stored_and_code_is_not_in_response_or_logs(client, caplog):
    caplog.set_level(logging.DEBUG)
    r = register(client)
    code = last_code(EMAIL)
    otp = EmailOTP.objects.get()
    assert len(otp.code_hash) == 64 and code not in (otp.code_hash, otp.salt)
    assert code not in r.content.decode()
    assert all(code not in rec.getMessage() for rec in caplog.records)
    assert otp.purpose == "REGISTRATION" and otp.email == EMAIL and otp.max_attempts == 5
    assert timedelta(minutes=4) < otp.expires_at - otp.created_at <= timedelta(minutes=10)


def test_correct_code_activates_account_and_signs_in(client):
    register(client)
    r = verify(client, last_code(EMAIL))
    assert r.status_code == 200
    body = r.json()
    assert body["access"] and body["user"]["status"] == "ACTIVE" and body["user"]["email_verified"] is True
    cookie = r.cookies["hakio_refresh"]
    assert cookie["httponly"] and cookie["samesite"] == "Lax"
    assert "refresh" not in body  # refresh token never reaches JavaScript
    assert EmailOTP.objects.get().status == "USED"


def test_incorrect_code_counts_attempts(client):
    register(client)
    real = last_code(EMAIL)
    r = verify(client, wrong_code(real))
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_code"
    assert EmailOTP.objects.get().attempts == 1


def test_malformed_code_rejected(client):
    register(client)
    assert verify(client, "12ab56").status_code == 400
    assert verify(client, "123").status_code == 400


def test_expired_code(client):
    register(client)
    code = last_code(EMAIL)
    EmailOTP.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    r = verify(client, code)
    assert r.status_code == 400 and r.json()["error"]["code"] == "code_expired"
    assert EmailOTP.objects.get().status == "EXPIRED"


def test_code_cannot_be_reused(client):
    register(client)
    code = last_code(EMAIL)
    assert verify(client, code).status_code == 200
    again = verify(client, code)
    assert again.status_code == 400 and again.json()["error"]["code"] == "invalid_code"


def test_resend_cooldown_blocks_rapid_resends(client):
    register(client)
    assert len(mail.outbox) == 1
    r = client.post(RESEND, {"email": EMAIL}, format="json")
    assert r.status_code == 202 and r.json()["cooldown_seconds"] == 60
    assert len(mail.outbox) == 1  # inside the 60s cooldown nothing is sent
    EmailOTP.objects.update(created_at=timezone.now() - timedelta(seconds=61))
    client.post(RESEND, {"email": EMAIL}, format="json")
    assert len(mail.outbox) == 2


def test_new_code_invalidates_previous_ones(client):
    register(client)
    first = last_code(EMAIL)
    EmailOTP.objects.update(created_at=timezone.now() - timedelta(seconds=61))
    client.post(RESEND, {"email": EMAIL}, format="json")
    second = last_code(EMAIL)
    assert EmailOTP.objects.filter(status="ACTIVE").count() == 1
    assert EmailOTP.objects.filter(status="SUPERSEDED").count() == 1
    if first != second:
        assert verify(client, first).status_code == 400
    assert verify(client, second).status_code == 200
    assert EmailOTP.objects.order_by("-created_at").first().resend_count == 1


def test_max_five_attempts_then_locked_even_for_correct_code(client):
    register(client)
    real = last_code(EMAIL)
    bad = wrong_code(real)
    codes = [verify(client, bad).json()["error"]["code"] for _ in range(5)]
    assert codes == ["invalid_code"] * 4 + ["too_many_attempts"]
    locked = verify(client, real)
    assert locked.status_code == 429 and locked.json()["error"]["code"] == "too_many_attempts"
    assert EmailOTP.objects.get().status == "LOCKED"
    # a fresh code unlocks the flow
    EmailOTP.objects.update(created_at=timezone.now() - timedelta(seconds=61), status="EXPIRED")
    client.post(RESEND, {"email": EMAIL}, format="json")
    assert verify(client, last_code(EMAIL)).status_code == 200


def test_hourly_issue_cap(client):
    register(client)
    for _ in range(10):
        EmailOTP.objects.filter(status="ACTIVE").update(created_at=timezone.now() - timedelta(seconds=61))
        client.post(RESEND, {"email": EMAIL}, format="json")
    assert EmailOTP.objects.count() == 6  # OTP_MAX_ISSUES_PER_HOUR


def test_email_delivery_failure_is_handled_safely(client, caplog):
    with mock.patch("apps.notifications.providers.DjangoMailProvider.send", side_effect=EmailDeliveryError("SMTPAuthenticationError: bad creds")):
        r = register(client)
    assert r.status_code == 503 and r.json()["error"]["code"] == "email_delivery_failed"
    from django.contrib.auth import get_user_model
    assert get_user_model().objects.get(email=EMAIL).status == AccountStatus.PENDING_EMAIL_VERIFICATION
    assert EmailDeliveryRecord.objects.get().status == "FAILED"
    assert not EmailOTP.objects.filter(status="ACTIVE").exists()  # undelivered code doesn't block a retry
    # user can immediately resend once SMTP works again
    assert client.post(RESEND, {"email": EMAIL}, format="json").status_code == 202
    assert verify(client, last_code(EMAIL)).status_code == 200


def test_resend_reports_delivery_failure(client):
    register(client)
    EmailOTP.objects.update(created_at=timezone.now() - timedelta(seconds=61))
    with mock.patch("apps.notifications.providers.DjangoMailProvider.send", side_effect=EmailDeliveryError("timeout")):
        r = client.post(RESEND, {"email": EMAIL}, format="json")
    assert r.status_code == 503 and r.json()["error"]["code"] == "email_delivery_failed"


def test_unknown_email_gets_the_same_answers(client):
    register(client)
    known = client.post(RESEND, {"email": EMAIL}, format="json")
    unknown = client.post(RESEND, {"email": "ghost@example.com"}, format="json")
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json()
    bad = verify(client, "123456", email="ghost@example.com")
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_code"


def test_rate_limit_on_resend_by_ip(client, monkeypatch):
    monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "otp_resend", "3/hour")
    statuses = [client.post(RESEND, {"email": f"u{i}@example.com"}, format="json").status_code for i in range(5)]
    assert statuses == [202, 202, 202, 429, 429]
    r = client.post(RESEND, {"email": "u9@example.com"}, format="json")
    assert r.json()["error"]["code"] == "rate_limited" and "Retry-After" in r


def test_rate_limit_on_verify_per_email(client, monkeypatch):
    monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "otp_verify", "4/minute")
    register(client)
    results = [verify(client, "123456").status_code for _ in range(6)]
    assert 429 in results[4:]


def test_rate_limit_on_registration(client, monkeypatch):
    monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "register", "2/hour")
    codes = [register(client, email=f"a{i}@example.com", username=f"user_{i}x").status_code for i in range(4)]
    assert codes == [202, 202, 429, 429]
