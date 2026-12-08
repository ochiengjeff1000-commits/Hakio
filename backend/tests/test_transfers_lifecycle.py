from datetime import timedelta

import pytest
from django.utils import timezone

from apps.lifecycle.models import LifecycleEvent, OwnershipTransfer

from .conftest import BASE, give_role, laptop_payload, reg_product, staff
from .test_organizations import make_business

pytestmark = pytest.mark.django_db


def test_direct_transfer_moves_ownership_keeps_identity_and_history(two_users, client):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    t = ca.post(f"{BASE}/products/{p['id']}/transfers/", {"to_username": "bola_k", "note": "Sold offline"}, format="json")
    assert t.status_code == 201
    tid = t.json()["id"]
    assert ca.post(f"{BASE}/transfers/{tid}/accept/").status_code == 404  # only recipient accepts
    assert cb.post(f"{BASE}/transfers/{tid}/accept/").status_code == 200
    d = cb.get(f"{BASE}/products/{p['id']}/").json()
    assert d["hakio_id"] == p["hakio_id"] and d["ownership"]["label"] == "@bola_k" and d["ownership"]["status"] == "CLAIMED"
    assert ca.get(f"{BASE}/products/{p['id']}/").status_code == 404
    passport = client.get(f"{BASE}/passport/{p['hakio_id']}/").json()
    assert passport["ownership_changes"] == 1 and any(e["summary"] == "Ownership transferred" for e in passport["timeline"])
    assert "bola" not in str(passport) and "amina" not in str(passport)


def test_transfer_rules(two_users, user_factory):
    (ua, _, ca), (ub, _, cb) = two_users
    p = reg_product(ca)
    url = f"{BASE}/products/{p['id']}/transfers/"
    assert cb.post(url, {"to_username": "amina_o"}, format="json").status_code == 404  # not the owner
    assert ca.post(url, {"to_username": "amina_o"}, format="json").status_code == 400  # to yourself
    assert ca.post(url, {"to_username": "ghost_user"}, format="json").status_code == 400
    assert ca.post(url, {"to_username": "bola_k"}, format="json").status_code == 201
    assert ca.post(url, {"to_username": "bola_k"}, format="json").status_code == 409  # one pending transfer
    tid = OwnershipTransfer.objects.get().id
    assert cb.post(f"{BASE}/transfers/{tid}/decline/").json()["status"] == "DECLINED"
    assert ca.post(url, {"to_username": "bola_k"}, format="json").status_code == 201
    tid2 = OwnershipTransfer.objects.filter(status="PENDING").get().id
    assert ca.post(f"{BASE}/transfers/{tid2}/cancel/").json()["status"] == "CANCELLED"
    assert len(ca.get(f"{BASE}/transfers/").json()) == 2


def test_transfer_expires(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    ca.post(f"{BASE}/products/{p['id']}/transfers/", {"to_username": "bola_k"}, format="json")
    OwnershipTransfer.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    tid = OwnershipTransfer.objects.get().id
    assert cb.post(f"{BASE}/transfers/{tid}/accept/").status_code == 404
    assert OwnershipTransfer.objects.get().status == "EXPIRED"


def test_confirmed_stolen_product_cannot_change_hands_even_with_pending_offer(two_users, user_factory):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    ca.post(f"{BASE}/products/{p['id']}/transfers/", {"to_username": "bola_k"}, format="json")
    ca.post(f"{BASE}/products/{p['id']}/reports/", dict(kind="STOLEN", description="Stolen from my car overnight, window smashed.", incident_date="2026-11-01"), format="json")
    t = OwnershipTransfer.objects.get()
    assert t.status == "BLOCKED"  # blocked the moment the report was filed
    assert cb.post(f"{BASE}/transfers/{t.id}/accept/").status_code == 404
    assert ca.post(f"{BASE}/products/{p['id']}/transfers/", {"to_username": "bola_k"}, format="json").status_code == 409


def test_transfer_blocked_at_acceptance_if_status_changed_in_between(two_users, user_factory):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    ca.post(f"{BASE}/products/{p['id']}/transfers/", {"to_username": "bola_k"}, format="json")
    t = OwnershipTransfer.objects.get()
    from apps.products.models import Product
    Product.objects.filter(pk=p["id"]).update(security_status="DISPUTED")  # status changed without going through the hook
    r = cb.post(f"{BASE}/transfers/{t.id}/accept/")
    assert r.status_code == 409 and r.json()["error"]["code"] == "transfer_blocked"
    t.refresh_from_db()
    assert t.status == "BLOCKED" and t.block_reason == "security_status_disputed"  # outcome persisted, not rolled back


def test_owner_reported_events_are_labelled_and_validated(user_factory, client):
    _, _, c = user_factory()
    p = reg_product(c)
    url = f"{BASE}/products/{p['id']}/events/"
    assert c.post(url, {"kind": "REPAIR", "summary": "Screen replaced", "public": True}, format="json").status_code == 201
    assert c.post(url, {"kind": "MANUFACTURED", "summary": "pretend"}, format="json").status_code == 400  # owners can't assert supply chain
    assert c.post(url, {"kind": "REPAIR", "summary": "x", "occurred_at": "2999-01-01T00:00:00Z"}, format="json").status_code == 400
    tl = client.get(f"{BASE}/passport/{p['hakio_id']}/").json()["timeline"]
    assert any(e["summary"] == "Screen replaced" and "unverified" in e["source"] for e in tl)


def test_lifecycle_events_are_append_only(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    e = LifecycleEvent.objects.filter(product_id=p["id"]).first()
    e.summary = "tampered"
    with pytest.raises(RuntimeError):
        e.save()
    with pytest.raises(RuntimeError):
        e.delete()


def test_supply_chain_events_need_verified_organization_of_right_type(user_factory, client):
    p_owner, _, pc = user_factory()
    p = reg_product(pc)
    org_c, org_id = make_business(legal_name="Maker Ltd", org_type="MANUFACTURER", registration_number="M-1")
    url = f"{BASE}/organizations/{org_id}/lifecycle-events/"
    body = {"hakio_id": p["hakio_id"], "kind": "MANUFACTURED", "summary": "Assembled in Shenzhen, batch 42"}
    assert org_c.post(url, body, format="json").status_code == 403  # org not verified yet
    org_c.post(f"{BASE}/organizations/{org_id}/verification/", {}, format="json")
    vo, vc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    vc.post(f"{BASE}/admin/organizations/{org_id}/verification/", {"decision": "approve"}, format="json")
    assert org_c.post(url, {**body, "kind": "RETAIL_SALE", "summary": "Sold"}, format="json").status_code == 403  # manufacturer can't assert retail
    r = org_c.post(url, body, format="json")
    assert r.status_code == 201 and r.json()["organization"] == "Maker Ltd"
    tl = client.get(f"{BASE}/passport/{p['hakio_id']}/").json()["timeline"]
    mf = [e for e in tl if e["summary"].startswith("Assembled")][0]
    assert mf["organization"] == "Maker Ltd" and "verified organization" in mf["source"]
    assert org_c.post(url, {**body, "hakio_id": "HKO-0000-0000-0000"}, format="json").status_code == 404
    assert pc.post(url, body, format="json").status_code == 404  # non-members


def test_org_employee_cannot_record_events(user_factory):
    org_c, org_id = make_business(legal_name="Maker Ltd", org_type="MANUFACTURER", registration_number="M-1")
    emp, _, ec = user_factory(email="emp@example.com", username="emp_one")
    from .test_organizations import add_member
    add_member(org_c, org_id, ec, "emp_one", "employee")
    assert ec.post(f"{BASE}/organizations/{org_id}/lifecycle-events/", {"hakio_id": "HKO-0000-0000-0000", "kind": "MANUFACTURED", "summary": "x"}, format="json").status_code == 403


def test_org_to_customer_retail_handover_via_transfer(user_factory):
    org_c, org_id = make_business(legal_name="Shop Ltd", org_type="RETAILER", registration_number="S-1")
    p = org_c.post(f"{BASE}/products/", laptop_payload(serial="SHOPSTOCK001", organization_id=org_id), format="json").json()
    _, _, buyer = user_factory()
    assert org_c.post(f"{BASE}/products/{p['id']}/transfers/", {"to_username": "amina_o"}, format="json").status_code == 201
    tid = OwnershipTransfer.objects.get().id
    assert buyer.post(f"{BASE}/transfers/{tid}/accept/").status_code == 200
    assert buyer.get(f"{BASE}/products/{p['id']}/").json()["ownership"]["is_organization"] is False
    assert org_c.get(f"{BASE}/products/").json() == []
