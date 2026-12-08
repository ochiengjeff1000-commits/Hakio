import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from .conftest import BASE, PASSWORD

pytestmark = pytest.mark.django_db


def test_passwords_are_hashed_with_django_hasher(user_factory):
    user, _, _ = user_factory()
    assert user.password.startswith(("pbkdf2_", "argon2", "md5$")) and PASSWORD not in user.password


def test_verification_status_keeps_kinds_separate(user_factory):
    _, _, c = user_factory(phone="+254 700 000 111")
    v = c.get(f"{BASE}/verification/status/").json()
    assert v["email"]["status"] == "VERIFIED"
    assert v["phone"]["status"] == "NOT_VERIFIED" and v["phone"]["provided"] is True
    assert v["identity"]["status"] == "NOT_STARTED"
    assert v["product"]["available"] is False
    assert "verified" not in v  # no single generic VERIFIED flag


def test_profile_update_and_photo_validation(user_factory):
    user, _, c = user_factory()
    r = c.patch(f"{BASE}/account/profile/", {"first_name": "Amina B", "country": "UG", "phone": "+256 700 000 111"}, format="json")
    assert r.status_code == 200 and r.json()["profile"]["country"] == "UG" and r.json()["first_name"] == "Amina B"
    bad = SimpleUploadedFile("x.png", b"<?php echo 1; ?>", content_type="image/png")
    assert c.patch(f"{BASE}/account/profile/", {"photo": bad}, format="multipart").status_code == 400
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "orange").save(buf, "PNG")
    good = SimpleUploadedFile("a.png", buf.getvalue(), content_type="image/png")
    r = c.patch(f"{BASE}/account/profile/", {"photo": good}, format="multipart")
    assert r.status_code == 200 and r.json()["profile"]["photo_url"].endswith(".jpg")
    assert c.patch(f"{BASE}/account/profile/", {"country": "ZZ"}, format="json").status_code == 400


def test_profile_cannot_change_status_roles_or_email(user_factory):
    user, _, c = user_factory()
    c.patch(f"{BASE}/account/profile/", {"status": "SUSPENDED", "is_staff": True, "email": "evil@example.com",
                                          "roles": ["super_admin"]}, format="json")
    user.refresh_from_db()
    assert user.status == "ACTIVE" and not user.is_staff and user.email == "amina@example.com"


def test_notifications_and_preferences(user_factory):
    _, _, c = user_factory()
    items = c.get(f"{BASE}/notifications/").json()
    assert items and not items[0]["read"]
    assert c.post(f"{BASE}/notifications/{items[0]['id']}/read/").json()["read"] is True
    assert c.post(f"{BASE}/notifications/read-all/").status_code == 200
    p = c.patch(f"{BASE}/account/notification-preferences/", {"product_updates": True, "security_emails": False}, format="json").json()
    assert p["product_updates"] is True and p["security_emails"] is True  # security emails can't be switched off


def test_notifications_are_private(user_factory):
    _, _, a = user_factory()
    _, _, b = user_factory(email="bola@example.com", username="bola_k")
    nid = a.get(f"{BASE}/notifications/").json()[0]["id"]
    assert b.post(f"{BASE}/notifications/{nid}/read/").status_code == 404


def test_privacy_requests_and_consents(user_factory):
    _, _, c = user_factory()
    r = c.post(f"{BASE}/account/privacy-requests/", {"kind": "EXPORT"}, format="json")
    assert r.status_code == 201 and r.json()["status"] == "RECEIVED"
    assert len(c.get(f"{BASE}/account/privacy-requests/").json()) == 1
    assert {x["document"] for x in c.get(f"{BASE}/account/consents/").json()} == {"TERMS", "PRIVACY"}


def test_security_activity_feed(user_factory):
    _, _, c = user_factory()
    types = {e["type"] for e in c.get(f"{BASE}/account/security-activity/").json()}
    assert {"email_verified", "login_success"} <= types


def test_public_meta_options_and_health(client):
    o = client.get(f"{BASE}/meta/options/").json()
    assert any(c["code"] == "KE" for c in o["countries"]) and len(o["organization_types"]) == 9
    assert client.get(f"{BASE}/health/").json()["status"] == "ok"


def test_openapi_schema_and_swagger_render(client):
    r = client.get(f"{BASE}/schema/")
    assert r.status_code == 200 and b"/api/v1/auth/login/" in r.content
    assert client.get(f"{BASE}/docs/").status_code == 200


def test_error_shape_is_standardised(client):
    r = client.post(f"{BASE}/auth/login/", {}, format="json")
    err = r.json()["error"]
    assert r.status_code == 400 and set(err) == {"code", "message", "details"} and err["code"] == "validation_error"
