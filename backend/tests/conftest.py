import re

import pytest
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.access.models import Role
from apps.access.services import grant_role

BASE = "/api/v1"
PASSWORD = "Tr1cky-Horse-Battery-77"


@pytest.fixture(autouse=True)
def _clean_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    return APIClient()


def individual_payload(**over):
    data = dict(first_name="Amina", last_name="Otieno", username="amina_o", email="amina@example.com",
                password=PASSWORD, password_confirm=PASSWORD, country="KE", accept_terms=True, accept_privacy=True)
    data.update(over)
    return data


def business_payload(**over):
    data = dict(legal_name="Nairobi Devices Ltd", trading_name="NairobiDevices", org_type="RETAILER", country="KE",
                registration_number="PVT-2020-1234", email="ops@nairobidevices.example", phone="+254 700 111 222",
                address="Moi Avenue, Nairobi", website="https://nairobidevices.example", first_name="Wanjiku",
                last_name="Kamau", position="Managing Director", username="nairobi_devices", password=PASSWORD,
                password_confirm=PASSWORD, accept_terms=True, accept_privacy=True)
    data.update(over)
    return data


def last_code(email):
    """Pull the 6-digit code out of the most recent email sent to `email`."""
    for m in reversed(mail.outbox):
        if email in m.to:
            found = re.search(r"verification code: (\d{6})", m.body)
            if found:
                return found.group(1)
    raise AssertionError(f"no OTP email for {email}")


def register_and_verify(client, email="amina@example.com", username="amina_o", **over):
    r = client.post(f"{BASE}/auth/register/individual/", individual_payload(email=email, username=username, **over), format="json")
    assert r.status_code == 202, r.content
    v = client.post(f"{BASE}/auth/verify-email/", {"email": email, "code": last_code(email)}, format="json")
    assert v.status_code == 200, v.content
    return v.json()


def login(client, identifier, password=PASSWORD):
    return client.post(f"{BASE}/auth/login/", {"identifier": identifier, "password": password}, format="json")


@pytest.fixture
def user_factory(db):
    """Create ACTIVE verified users straight through the API; returns (user, access_token, client)."""
    from django.contrib.auth import get_user_model

    def make(email="amina@example.com", username="amina_o", **over):
        c = APIClient()
        data = register_and_verify(c, email=email, username=username, **over)
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {data['access']}")
        return get_user_model().objects.get(email=email), data["access"], c

    return make


def give_role(user, slug):
    grant_role(user, Role.objects.get(slug=slug))


# ---------------------------------------------------------------- platform helpers
def make_imei(seed: int) -> str:
    """A syntactically valid 15-digit IMEI (Luhn check digit computed)."""
    body = f"35{seed:012d}"[:14]
    total = 0
    for i, ch in enumerate(reversed(body)):
        d = int(ch)
        if i % 2 == 0:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return body + str((10 - total % 10) % 10)


def laptop_payload(serial="C02XK1ABCD12", **over):
    d = dict(category="LAPTOP", brand="Dell", model_name="Latitude 5420", identifiers=[{"kind": "SERIAL", "value": serial}],
             attributes={"color": "Silver", "ram_gb": 16}, condition="GOOD", declare_ownership=True)
    d.update(over)
    return d


def phone_payload(seed=1, **over):
    d = dict(category="SMARTPHONE", brand="Samsung", model_name="Galaxy S23", identifiers=[{"kind": "IMEI", "value": make_imei(seed)}],
             attributes={"color": "Black", "storage_gb": 256}, condition="LIKE_NEW", declare_ownership=True)
    d.update(over)
    return d


def reg_product(client, payload=None):
    r = client.post(f"{BASE}/products/", payload or laptop_payload(), format="json")
    assert r.status_code == 201, r.content
    return r.json()


def staff(user_factory, slug, email, username):
    user, _, c = user_factory(email=email, username=username)
    give_role(user, slug)
    return user, c


@pytest.fixture
def two_users(user_factory):
    a = user_factory(email="amina@example.com", username="amina_o")
    b = user_factory(email="bola@example.com", username="bola_k")
    return a, b


@pytest.fixture(autouse=True)
def _reset_fake_ai():
    from tests.fake_ai import FakeAI
    FakeAI.calls, FakeAI.responses, FakeAI.fail = [], {}, False
    yield
