import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.access.models import UserRole
from apps.accounts.models import AccountStatus, UserConsent
from apps.organizations.models import Organization, OrganizationMember

from .conftest import BASE, PASSWORD, business_payload, individual_payload, last_code, login, register_and_verify

pytestmark = pytest.mark.django_db
User = get_user_model()
REG = f"{BASE}/auth/register/individual/"
BIZ = f"{BASE}/auth/register/business/"


def test_individual_registration_success(client):
    r = client.post(REG, individual_payload(phone="+254 711 000 111"), format="json")
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "verification_required" and body["email"] == "amina@example.com"
    assert "code" not in str(body).lower().replace("verification_required", "")  # OTP never in the response
    u = User.objects.get(email="amina@example.com")
    assert u.status == AccountStatus.PENDING_EMAIL_VERIFICATION and u.email_verified_at is None
    assert u.check_password(PASSWORD) and u.password != PASSWORD
    assert u.profile.country == "KE" and u.profile.phone_verified_at is None
    assert UserConsent.objects.filter(user=u).count() == 2
    assert UserRole.objects.filter(user=u, role__slug="consumer").exists()
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["amina@example.com"]


def test_phone_and_photo_are_optional(client):
    assert client.post(REG, individual_payload(), format="json").status_code == 202


def test_email_is_normalised(client):
    client.post(REG, individual_payload(email="  Amina@Example.COM "), format="json")
    assert User.objects.filter(email="amina@example.com").exists()


@pytest.mark.parametrize("email", ["not-an-email", "a@b", "", "x" * 300 + "@example.com"])
def test_invalid_email(client, email):
    r = client.post(REG, individual_payload(email=email), format="json")
    assert r.status_code == 400 and "email" in r.json()["error"]["details"]


def test_duplicate_email_does_not_reveal_existence(client, db):
    register_and_verify(client)
    mail.outbox.clear()
    fresh = type(client)()
    dup = fresh.post(REG, individual_payload(username="someone_else"), format="json")
    new = fresh.post(REG, individual_payload(email="brand-new@example.com", username="brand_new"), format="json")
    assert dup.status_code == new.status_code == 202
    assert dup.json().keys() == new.json().keys()
    assert User.objects.filter(email="amina@example.com").count() == 1
    assert not User.objects.filter(username="someone_else").exists()
    # the real owner is warned, and no verification code goes to them
    owner_mail = [m for m in mail.outbox if m.to == ["amina@example.com"]]
    assert owner_mail and "verification code" not in owner_mail[0].body


def test_duplicate_username_case_insensitive(client):
    client.post(REG, individual_payload(), format="json")
    r = client.post(REG, individual_payload(email="other@example.com", username="AMINA_O"), format="json")
    assert r.status_code == 400 and "username" in r.json()["error"]["details"]


@pytest.mark.parametrize("name", ["ab", "1abc", "bad name", "a" * 31, "admin", "x..y", "x__y", "trailing_"])
def test_username_rules(client, name):
    r = client.post(REG, individual_payload(username=name), format="json")
    assert r.status_code == 400 and "username" in r.json()["error"]["details"]


def test_password_mismatch(client):
    r = client.post(REG, individual_payload(password_confirm="different-Password-1"), format="json")
    assert r.status_code == 400 and "password_confirm" in r.json()["error"]["details"]


@pytest.mark.parametrize("pw", ["short1A", "password1234", "1234567890123", "amina_o12345"])
def test_weak_passwords_rejected(client, pw):
    r = client.post(REG, individual_payload(password=pw, password_confirm=pw), format="json")
    assert r.status_code == 400 and "password" in r.json()["error"]["details"]


@pytest.mark.parametrize("field", ["first_name", "last_name", "username", "email", "password", "password_confirm",
                                   "country", "accept_terms", "accept_privacy"])
def test_missing_required_fields(client, field):
    data = individual_payload()
    data.pop(field)
    r = client.post(REG, data, format="json")
    assert r.status_code == 400 and field in r.json()["error"]["details"]


def test_terms_and_privacy_must_be_accepted(client):
    r = client.post(REG, individual_payload(accept_terms=False, accept_privacy=False), format="json")
    assert r.status_code == 400
    assert {"accept_terms", "accept_privacy"} <= set(r.json()["error"]["details"])


def test_invalid_country(client):
    assert client.post(REG, individual_payload(country="ZZ"), format="json").status_code == 400


def test_invalid_phone(client):
    assert client.post(REG, individual_payload(phone="abc"), format="json").status_code == 400


def test_photo_must_be_a_real_image(client):
    bad = SimpleUploadedFile("x.jpg", b"not an image", content_type="image/jpeg")
    r = client.post(REG, {**individual_payload(), "photo": bad}, format="multipart")
    assert r.status_code == 400 and "photo" in r.json()["error"]["details"]


def test_valid_photo_is_reencoded(client):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (900, 900), "navy").save(buf, "PNG")
    up = SimpleUploadedFile("me.png", buf.getvalue(), content_type="image/png")
    r = client.post(REG, {**individual_payload(), "photo": up}, format="multipart")
    assert r.status_code == 202
    photo = User.objects.get(email="amina@example.com").profile.photo
    assert photo.name.endswith(".jpg")
    assert max(Image.open(photo.path).size) <= 512


def test_preregistration_hijack_is_blocked(client):
    """An attacker registers a victim's email first with a password they know. When the real owner
    registers, the attacker's pending account must be replaced - not inherited."""
    client.post(REG, individual_payload(password="Attacker-Pass-9988", password_confirm="Attacker-Pass-9988",
                                        username="attacker1"), format="json")
    mail.outbox.clear()
    victim = type(client)()
    assert victim.post(REG, individual_payload(username="real_victim"), format="json").status_code == 202
    assert victim.post(f"{BASE}/auth/verify-email/", {"email": "amina@example.com", "code": last_code("amina@example.com")},
                       format="json").status_code == 200
    assert login(client, "amina@example.com", "Attacker-Pass-9988").status_code == 401
    assert login(client, "amina@example.com").status_code == 200
    assert User.objects.filter(email="amina@example.com").count() == 1


def test_business_registration_success(client):
    r = client.post(BIZ, business_payload(), format="json")
    assert r.status_code == 202, r.content
    u = User.objects.get(email="ops@nairobidevices.example")
    assert u.account_type == "BUSINESS" and u.status == AccountStatus.PENDING_EMAIL_VERIFICATION
    org = Organization.objects.get(legal_name="Nairobi Devices Ltd")
    assert org.verification_status == "NOT_STARTED"  # registering never means verified
    m = OrganizationMember.objects.get(organization=org, user=u)
    assert m.role.slug == "owner" and m.job_title == "Managing Director"
    assert UserConsent.objects.filter(user=u, document="ORGANIZATION_TERMS").exists()


def test_business_registration_number_required_for_companies(client):
    r = client.post(BIZ, business_payload(registration_number=""), format="json")
    assert r.status_code == 400 and "registration_number" in r.json()["error"]["details"]


def test_business_registration_number_optional_for_education(client):
    r = client.post(BIZ, business_payload(org_type="EDUCATIONAL", registration_number=""), format="json")
    assert r.status_code == 202


def test_invalid_organization_information(client):
    for over in [dict(org_type="SPACESHIP"), dict(website="not a url"), dict(phone="x"), dict(country="XX"),
                 dict(legal_name=""), dict(address=""), dict(position="")]:
        assert client.post(BIZ, business_payload(**over), format="json").status_code == 400, over


def test_business_duplicate_registration_number(client):
    assert client.post(BIZ, business_payload(), format="json").status_code == 202
    r = client.post(BIZ, business_payload(email="b@example.com", username="biz_two"), format="json")
    assert r.status_code == 400 and "registration_number" in r.json()["error"]["details"]


def test_business_missing_required_fields(client):
    for field in ["legal_name", "org_type", "country", "email", "phone", "address", "first_name", "last_name",
                  "position", "username", "password", "password_confirm", "accept_terms", "accept_privacy"]:
        data = business_payload()
        data.pop(field)
        assert client.post(BIZ, data, format="json").status_code == 400, field
