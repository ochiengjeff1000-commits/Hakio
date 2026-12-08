import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.products import services as ps
from apps.products.models import IdentifierKind, Product, ProductIdentifier

from .conftest import BASE, give_role, laptop_payload, make_imei, phone_payload, reg_product, staff

pytestmark = pytest.mark.django_db


def png(size=(40, 40)):
    b = io.BytesIO()
    Image.new("RGB", size, "teal").save(b, "PNG")
    return b.getvalue()


def test_hakio_id_format_checksum_and_uniqueness():
    ids = {ps.generate_hakio_id() for _ in range(30)}
    assert len(ids) == 30
    code = next(iter(ids))
    assert ps.valid_hakio_id(code) and code.startswith("HKO-") and len(code) == 18
    flipped = code[:-1] + ("0" if code[-1] != "0" else "1")
    assert not ps.valid_hakio_id(flipped)
    assert not ps.valid_hakio_id("HKO-AAAA-BBBB-CCCC") and not ps.valid_hakio_id("nonsense")


@pytest.mark.parametrize("value,ok", [("356938035643809", True), ("356938035643808", False), ("12345", False), ("abcdefghijklmno", False), ("000000000000000", False)])
def test_imei_validation(value, ok):
    from django.core.exceptions import ValidationError
    if ok:
        assert ps.normalize_identifier("IMEI", value) == value
    else:
        with pytest.raises(ValidationError):
            ps.normalize_identifier("IMEI", value)


@pytest.mark.parametrize("serial", ["UNKNOWN", "0000000000", "AAAAAAAA", "N/A", "x", "TOBEFILLEDBYOEM"])
def test_fake_serials_rejected(serial):
    from django.core.exceptions import ValidationError
    with pytest.raises(ValidationError):
        ps.normalize_identifier("SERIAL", serial)


def test_register_laptop_and_smartphone(user_factory):
    _, _, c = user_factory()
    laptop = reg_product(c)
    phone = reg_product(c, phone_payload(7))
    assert laptop["hakio_id"] != phone["hakio_id"]
    assert laptop["statuses"] == {"identity": "UNVERIFIED", "authenticity": "NOT_ASSESSED", "ownership": "CLAIMED", "security": "CLEAR"}
    assert laptop["ownership"]["status"] == "CLAIMED" and laptop["can_manage"] is True
    assert {p["category"] for p in c.get(f"{BASE}/products/").json()} == {"LAPTOP", "SMARTPHONE"}
    assert Product.objects.count() == 2
    assert ProductIdentifier.objects.filter(kind="IMEI").count() == 1


def test_registration_validation(user_factory):
    _, _, c = user_factory()
    url = f"{BASE}/products/"
    bad = [laptop_payload(declare_ownership=False), laptop_payload(identifiers=[]), laptop_payload(identifiers=[{"kind": "IMEI", "value": make_imei(3)}]),
           phone_payload(identifiers=[{"kind": "SERIAL", "value": "R58M123ABCD"}]), phone_payload(identifiers=[{"kind": "IMEI", "value": "123456789012345"}]),
           laptop_payload(identifiers=[{"kind": "SERIAL", "value": "ABCDE12345"}, {"kind": "SERIAL", "value": "ABCDE12346"}]), laptop_payload(category="TOASTER"),
           laptop_payload(brand=""), laptop_payload(condition="MINT")]
    for payload in bad:
        assert c.post(url, payload, format="json").status_code == 400, payload
    assert Product.objects.count() == 0


def test_requires_authentication_and_active_account(client, user_factory):
    assert client.post(f"{BASE}/products/", laptop_payload(), format="json").status_code == 401
    user, _, c = user_factory()
    user.status = "UNDER_REVIEW"
    user.save()
    assert c.post(f"{BASE}/products/", laptop_payload(), format="json").status_code == 403


def test_identifier_is_never_overwritten_and_conflict_opens_review(two_users):
    (ua, _, ca), (ub, _, cb) = two_users
    original = reg_product(ca)
    r = cb.post(f"{BASE}/products/", laptop_payload(serial="c02 xk1-abcd12", claim_note="It's mine, here's the receipt"), format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "identifier_conflict"
    assert Product.objects.count() == 1  # no second identity for the same device
    p = Product.objects.get()
    assert p.security_status == "DISPUTED"
    assert ca.get(f"{BASE}/products/{original['id']}/").json()["ownership"]["label"] == "@amina_o"  # existing record stands
    from apps.trust.models import IdentityConflict
    assert IdentityConflict.objects.get().claimant == ub
    assert "amina" not in r.content.decode() and "bola" not in ca.get(f"{BASE}/notifications/").content.decode()
    again = cb.post(f"{BASE}/products/", laptop_payload(), format="json")  # same claimant: no duplicate case
    assert again.status_code == 409 and IdentityConflict.objects.count() == 1


def test_owner_reregistering_gets_pointer_not_duplicate(user_factory):
    _, _, c = user_factory()
    first = reg_product(c)
    r = c.post(f"{BASE}/products/", laptop_payload(), format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_registered_by_you"
    assert r.json()["error"]["details"]["product_id"] == first["id"]


def test_details_are_private_to_owner_and_staff(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    assert cb.get(f"{BASE}/products/{p['id']}/").status_code == 404
    assert cb.patch(f"{BASE}/products/{p['id']}/", {"condition": "POOR"}, format="json").status_code == 404
    assert cb.get(f"{BASE}/products/").json() == []


def test_owner_can_update_condition_but_not_identifiers(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    r = c.patch(f"{BASE}/products/{p['id']}/", {"condition": "FAIR", "attributes": {"color": "Grey"}, "identifiers": [{"kind": "SERIAL", "value": "ZZZZZ99999"}]}, format="json")
    assert r.status_code == 200 and r.json()["condition"] == "FAIR" and r.json()["attributes"]["color"] == "Grey"
    assert r.json()["identifiers"] == [{"kind": "SERIAL", "value": "C02XK1ABCD12"}]
    assert any(e["kind"] == "CONDITION_CHANGED" for e in c.get(f"{BASE}/products/{p['id']}/events/").json())


def test_public_passport_hides_personal_data_and_keeps_statuses_separate(user_factory, client):
    _, _, c = user_factory()
    p = reg_product(c)
    r = client.get(f"{BASE}/passport/{p['hakio_id']}/")
    assert r.status_code == 200
    body, text = r.json(), r.content.decode()
    for secret in ("amina", "example.com", "C02XK1ABCD12"):
        assert secret not in text
    assert body["identifiers"] == [{"kind": "SERIAL", "masked": "••••••••AB12"[:8] + "CD12"}] or body["identifiers"][0]["masked"].endswith("CD12")
    assert set(body["statuses"]) == {"identity", "authenticity", "ownership", "security", "security_message"}
    assert body["statuses"]["authenticity"] == "NOT_ASSESSED" and "verified" not in body
    assert any("manufacturer" in n.lower() for n in body["notes"])
    assert body["timeline"][0]["summary"] == "Registered on HAKIO"
    assert client.get(f"{BASE}/passport/HKO-AAAA-BBBB-CCCC/").status_code == 404
    assert client.get(f"{BASE}/passport/not-a-code/").status_code == 404


def test_qr_code_is_svg_pointing_at_passport(client, user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    r = client.get(f"{BASE}/passport/{p['hakio_id']}/qr.svg")
    assert r.status_code == 200 and r["Content-Type"] == "image/svg+xml" and b"<svg" in r.content


def test_evidence_upload_is_validated_private_and_access_controlled(two_users, settings):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    url = f"{BASE}/products/{p['id']}/evidence/"
    good = ca.post(url, {"kind": "PURCHASE", "file": SimpleUploadedFile("r.png", png(), content_type="image/png")}, format="multipart")
    assert good.status_code == 201 and good.json()["status"] == "SUBMITTED"
    assert ca.get(f"{BASE}/products/{p['id']}/").json()["statuses"]["identity"] == "PENDING_REVIEW"
    assert ca.post(url, {"kind": "PURCHASE", "file": SimpleUploadedFile("evil.png", b"<?php system($_GET[0]); ?>", content_type="image/png")}, format="multipart").status_code == 400
    assert ca.post(url, {"kind": "PHOTO", "file": SimpleUploadedFile("a.pdf", b"%PDF-1.4 x", content_type="application/pdf")}, format="multipart").status_code == 400  # photos can't be PDFs
    pdf = ca.post(url, {"kind": "OWNERSHIP", "file": SimpleUploadedFile("a.pdf", b"%PDF-1.4 fake", content_type="application/pdf")}, format="multipart")
    assert pdf.status_code == 201 and pdf.json()["content_type"] == "application/pdf"
    big = SimpleUploadedFile("big.png", b"0" * (6 * 1024 * 1024), content_type="image/png")
    assert ca.post(url, {"kind": "OTHER", "file": big}, format="multipart").status_code == 400
    fid = good.json()["id"]
    f = ca.get(f"{url}{fid}/file/")
    assert f.status_code == 200 and f["Content-Type"] == "image/jpeg" and f["Cache-Control"] == "private, no-store" and f["X-Content-Type-Options"] == "nosniff"
    assert cb.get(f"{url}{fid}/file/").status_code == 404
    assert cb.post(url, {"kind": "OTHER", "file": SimpleUploadedFile("x.png", png(), content_type="image/png")}, format="multipart").status_code == 404
    from apps.products.models import ProductEvidence
    ev = ProductEvidence.objects.get(pk=fid)
    assert str(settings.PRIVATE_MEDIA_ROOT) in ev.file.path and str(settings.MEDIA_ROOT) not in ev.file.path
    with pytest.raises(ValueError):
        ev.file.url  # private files have no public URL


def test_staff_identity_verification_rules(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    plain_user, _, pc = user_factory(email="plain@example.com", username="plain_u")
    officer, oc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    url = f"{BASE}/staff/products/{p['hakio_id']}/identity/"
    assert pc.post(url, {"decision": "verify", "method": "x", "note": "y"}, format="json").status_code == 403
    assert oc.post(url, {"decision": "verify", "note": "looks right"}, format="json").status_code == 400  # method required
    assert oc.post(url, {"decision": "verify", "method": "Receipt matched serial", "note": "checked"}, format="json").status_code == 200
    assert c.get(f"{BASE}/products/{p['id']}/").json()["statuses"]["identity"] == "VERIFIED"
    assert c.get(f"{BASE}/products/{p['id']}/").json()["statuses"]["authenticity"] == "NOT_ASSESSED"  # identity != authenticity
    own, own_c = staff(user_factory, "verification_officer", "vo2@example.com", "vo_two")
    mine = reg_product(own_c, laptop_payload(serial="MYOWNSERIAL01"))
    assert own_c.post(f"{BASE}/staff/products/{mine['hakio_id']}/identity/", {"decision": "verify", "method": "m", "note": "n"}, format="json").status_code == 403


def test_authenticity_needs_inspector_method_and_is_separate(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    officer, oc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    insp, ic = staff(user_factory, "inspector", "in@example.com", "insp_one")
    url = f"{BASE}/staff/products/{p['hakio_id']}/authenticity/"
    assert oc.post(url, {"assessment": "AUTHENTIC", "method": "PHYSICAL_INSPECTION", "note": "n"}, format="json").status_code == 403
    assert ic.post(url, {"assessment": "AUTHENTIC", "method": "MANUFACTURER_API", "note": "n"}, format="json").status_code == 400  # no such integration
    assert ic.post(url, {"assessment": "AUTHENTIC", "method": "PHYSICAL_INSPECTION", "note": "Board and screen checked"}, format="json").status_code == 200
    d = c.get(f"{BASE}/products/{p['id']}/").json()
    assert d["statuses"]["authenticity"] == "AUTHENTIC" and d["statuses"]["identity"] == "UNVERIFIED"
    assert ic.post(f"{BASE}/staff/products/{reg_product(c, laptop_payload(serial='SECONDSERIAL1'))['hakio_id']}/authenticity/", {"assessment": "COUNTERFEIT", "method": "PHYSICAL_INSPECTION", "note": "fake board"}, format="json").status_code == 200
    assert Product.objects.get(identifiers__normalized="SECONDSERIAL1").security_status == "UNDER_REVIEW"  # counterfeit opens a case


def test_ownership_verification_needs_accepted_evidence(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    officer, oc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    url = f"{BASE}/staff/products/{p['hakio_id']}/ownership/"
    assert oc.post(url, {"note": "ok"}, format="json").status_code == 409
    up = c.post(f"{BASE}/products/{p['id']}/evidence/", {"kind": "PURCHASE", "file": SimpleUploadedFile("r.png", png(), content_type="image/png")}, format="multipart").json()
    assert c.post(f"{BASE}/staff/evidence/{up['id']}/review/", {"decision": "accept"}, format="json").status_code == 403
    assert oc.post(f"{BASE}/staff/evidence/{up['id']}/review/", {"decision": "reject"}, format="json").status_code == 400
    assert oc.post(f"{BASE}/staff/evidence/{up['id']}/review/", {"decision": "accept"}, format="json").status_code == 200
    assert oc.post(url, {"note": "receipt matches"}, format="json").status_code == 200
    assert c.get(f"{BASE}/products/{p['id']}/").json()["statuses"]["ownership"] == "VERIFIED"


def test_staff_lookup_by_serial(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    _, oc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    r = oc.get(f"{BASE}/staff/products/lookup/?q=c02xk1abcd12")
    assert r.status_code == 200 and r.json()["hakio_id"] == p["hakio_id"]
    assert c.get(f"{BASE}/staff/products/lookup/?q=c02xk1abcd12").status_code == 403


def test_organization_product_ownership_limits_and_plan_entitlement(user_factory, settings):
    from .test_organizations import make_business
    settings.FREE_ORG_PRODUCT_LIMIT = 2
    owner, org_id = make_business()
    for i in range(2):
        r = owner.post(f"{BASE}/products/", laptop_payload(serial=f"ORGSERIAL{i:03d}", organization_id=org_id), format="json")
        assert r.status_code == 201 and r.json()["ownership"]["is_organization"] is True
    r = owner.post(f"{BASE}/products/", laptop_payload(serial="ORGSERIAL999", organization_id=org_id), format="json")
    assert r.status_code == 402 and r.json()["error"]["code"] == "plan_limit_reached"
    assert len(owner.get(f"{BASE}/products/").json()) == 2
    _, _, stranger = user_factory(email="s@example.com", username="stranger_x")
    assert stranger.post(f"{BASE}/products/", laptop_payload(serial="ORGSERIAL777", organization_id=org_id), format="json").status_code == 403
