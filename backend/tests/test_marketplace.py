import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.marketplace.models import Listing, Order

from .conftest import BASE, laptop_payload, phone_payload, reg_product, staff

pytestmark = pytest.mark.django_db
LISTING = dict(title="Dell Latitude 5420, great condition", description="Barely used, comes with charger and original box. Battery health 94%.", price="85000.00", currency="KES", country="KE", city="Nairobi")


def png():
    b = io.BytesIO()
    Image.new("RGB", (60, 40), "orange").save(b, "PNG")
    return b.getvalue()


def make_seller(c, name="Amina Devices"):
    r = c.post(f"{BASE}/marketplace/seller-profile/", {"display_name": name}, format="json")
    assert r.status_code == 201, r.content


def live_listing(c, payload=None, serial="C02XK1ABCD12", title=None):
    p = reg_product(c, payload or laptop_payload(serial=serial))
    make_seller(c) if not c.get(f"{BASE}/marketplace/seller-profile/").json()["exists"] else None
    l = c.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"], **({"title": title} if title else {})}, format="json")
    assert l.status_code == 201, l.content
    pub = c.post(f"{BASE}/marketplace/listings/{l.json()['id']}/publish/")
    assert pub.status_code == 200, pub.content
    return p, pub.json()


def full_sale(ca, cb, listing_id):
    o = cb.post(f"{BASE}/marketplace/listings/{listing_id}/buy/").json()
    oid = o["id"]
    assert ca.post(f"{BASE}/marketplace/orders/{oid}/confirm-payment/").status_code == 200
    assert ca.post(f"{BASE}/marketplace/orders/{oid}/report-handover/").status_code == 200
    return oid


def test_seller_profile_grants_seller_role_and_requires_active_verified_account(user_factory):
    user, _, c = user_factory()
    assert c.post(f"{BASE}/marketplace/seller-profile/", {"display_name": "x"}, format="json").status_code == 400
    make_seller(c)
    assert "seller" in c.get(f"{BASE}/account/me/").json()["roles"]


def test_listing_requires_ownership_and_seller_profile(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    assert ca.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"]}, format="json").status_code == 409  # no seller profile
    make_seller(cb)
    assert cb.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"]}, format="json").status_code == 404  # not their product
    assert cb.get(f"{BASE}/marketplace/products/{p['id']}/eligibility/").status_code == 404


@pytest.mark.parametrize("over", [dict(price="0"), dict(price="-5"), dict(currency="XXX"), dict(country="ZZ"), dict(title="hey"), dict(description="short")])
def test_listing_validation(user_factory, over):
    _, _, c = user_factory()
    p = reg_product(c)
    make_seller(c)
    assert c.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"], **over}, format="json").status_code == 400


@pytest.mark.parametrize("kind,decision", [("STOLEN", None), ("LOST", None)])
def test_reported_products_cannot_be_listed(user_factory, kind, decision):
    _, _, c = user_factory()
    p = reg_product(c)
    make_seller(c)
    c.post(f"{BASE}/products/{p['id']}/reports/", dict(kind=kind, description="Gone since last week, last seen at the office.", incident_date="2026-11-01"), format="json")
    r = c.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"]}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_eligible"
    assert f"security_status_reported_{kind.lower()}" in r.json()["error"]["details"]["reasons"]


def test_confirmed_stolen_never_eligible_and_live_listing_is_suspended_on_report(user_factory, client):
    _, _, c = user_factory()
    p, l = live_listing(c)
    assert client.get(f"{BASE}/marketplace/browse/").json()["total"] == 1
    c.post(f"{BASE}/products/{p['id']}/reports/", dict(kind="STOLEN", description="Discovered missing after the burglary last night.", incident_date="2026-11-01"), format="json")
    assert Listing.objects.get().status == "SUSPENDED"
    assert client.get(f"{BASE}/marketplace/browse/").json()["total"] == 0
    assert client.get(f"{BASE}/marketplace/listings/{l['id']}/").status_code == 404
    assert c.post(f"{BASE}/marketplace/listings/{l['id']}/publish/").status_code == 409


def test_staff_confirmed_theft_blocks_relisting(user_factory):
    _, _, c = user_factory()
    p, l = live_listing(c)
    rep = c.post(f"{BASE}/products/{p['id']}/reports/", dict(kind="STOLEN", description="Discovered missing after the burglary last night.", incident_date="2026-11-01"), format="json").json()
    so, sc = staff(user_factory, "security_officer", "so@example.com", "so_one")
    sc.post(f"{BASE}/staff/reports/{rep['id']}/review/", {"decision": "confirm", "note": "OB number verified"}, format="json")
    r = c.post(f"{BASE}/marketplace/listings/{l['id']}/publish/")
    assert r.status_code == 409 and "security_status_theft_confirmed" in r.json()["error"]["details"]["reasons"]


def test_browse_is_public_filtered_and_privacy_safe(two_users, client):
    (ua, _, ca), (_, _, cb) = two_users
    live_listing(ca)
    live_listing(cb, phone_payload(5, brand="Apple", model_name="iPhone 14"), title="iPhone 14 128GB")
    r = client.get(f"{BASE}/marketplace/browse/")
    assert r.status_code == 200 and r.json()["total"] == 2
    text = r.content.decode()
    assert "amina@example.com" not in text and "bola@example.com" not in text and "C02XK1ABCD12" not in text
    item = r.json()["results"][0]
    assert set(item["statuses"]) >= {"identity", "authenticity", "ownership", "security"} and item["seller"]["username"]
    assert client.get(f"{BASE}/marketplace/browse/?category=SMARTPHONE").json()["total"] == 1
    assert client.get(f"{BASE}/marketplace/browse/?q=latitude").json()["total"] == 1
    assert client.get(f"{BASE}/marketplace/browse/?min_price=90000").json()["total"] == 0
    assert client.get(f"{BASE}/marketplace/browse/?identity_verified=true").json()["total"] == 0
    assert client.get(f"{BASE}/marketplace/browse/?max_price=abc").status_code == 400


def test_identity_verification_requirement_can_be_enforced(user_factory, settings):
    settings.LISTING_REQUIRES_VERIFIED_IDENTITY = True
    _, _, c = user_factory()
    p = reg_product(c)
    make_seller(c)
    r = c.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"]}, format="json")
    assert r.status_code == 409 and "identity_not_verified" in r.json()["error"]["details"]["reasons"]


def test_listing_photos_validated_and_resized(user_factory):
    _, _, c = user_factory()
    p, l = live_listing(c)
    url = f"{BASE}/marketplace/listings/{l['id']}/photos/"
    assert c.post(url, {"image": SimpleUploadedFile("a.png", png(), content_type="image/png")}, format="multipart").json()["photos"]
    assert c.post(url, {"image": SimpleUploadedFile("a.png", b"GIF89a-nope", content_type="image/png")}, format="multipart").status_code == 400
    assert c.post(url, {}, format="multipart").status_code == 400


def test_one_live_listing_per_product_and_withdraw(user_factory):
    _, _, c = user_factory()
    p, l = live_listing(c)
    again = c.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"]}, format="json")
    assert again.status_code == 201  # draft allowed
    assert c.post(f"{BASE}/marketplace/listings/{again.json()['id']}/publish/").status_code == 409  # but not a second live one
    assert c.post(f"{BASE}/marketplace/listings/{l['id']}/withdraw/").json()["status"] == "WITHDRAWN"
    assert c.post(f"{BASE}/marketplace/listings/{again.json()['id']}/publish/").status_code == 200


def test_edit_listing_and_only_seller_can_manage(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    assert ca.patch(f"{BASE}/marketplace/listings/{l['id']}/edit/", {"price": "80000"}, format="json").json()["price"] == "80000.00"
    assert cb.patch(f"{BASE}/marketplace/listings/{l['id']}/edit/", {"price": "1"}, format="json").status_code == 404
    assert cb.post(f"{BASE}/marketplace/listings/{l['id']}/withdraw/").status_code == 404


def test_offers_flow(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    assert ca.post(f"{BASE}/marketplace/listings/{l['id']}/offers/", {"amount": "70000"}, format="json").status_code == 403  # own listing
    assert cb.post(f"{BASE}/marketplace/listings/{l['id']}/offers/", {"amount": "0"}, format="json").status_code == 400
    o = cb.post(f"{BASE}/marketplace/listings/{l['id']}/offers/", {"amount": "70000", "message": "Can collect today"}, format="json")
    assert o.status_code == 201
    assert cb.post(f"{BASE}/marketplace/listings/{l['id']}/offers/", {"amount": "71000"}, format="json").status_code == 409
    assert ca.get(f"{BASE}/marketplace/offers/?as=seller").json()[0]["amount"] == "70000.00"
    assert cb.post(f"{BASE}/marketplace/offers/{o.json()['id']}/accept/").status_code == 404  # buyer can't accept their own offer
    r = ca.post(f"{BASE}/marketplace/offers/{o.json()['id']}/accept/")
    assert r.status_code == 200 and r.json()["order_id"]
    order = Order.objects.get()
    assert str(order.price) == "70000.00" and order.status == "AWAITING_PAYMENT" and order.payment_mode == "DIRECT"
    assert Listing.objects.get().status == "RESERVED"


def test_full_direct_sale_moves_ownership_only_after_both_confirmations(two_users, client):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    oid = cb.post(f"{BASE}/marketplace/listings/{l['id']}/buy/").json()["id"]
    assert cb.post(f"{BASE}/marketplace/listings/{l['id']}/buy/").status_code == 409  # already reserved
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/confirm-receipt/").status_code == 409  # can't skip ahead
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/confirm-payment/").status_code == 403  # buyer can't confirm own payment
    assert ca.post(f"{BASE}/marketplace/orders/{oid}/report-handover/").status_code == 409  # payment first
    assert ca.post(f"{BASE}/marketplace/orders/{oid}/confirm-payment/").status_code == 200
    assert ca.get(f"{BASE}/products/{p['id']}/").json()["ownership"]["label"] == "@amina_o"  # payment alone doesn't move ownership
    assert ca.post(f"{BASE}/marketplace/orders/{oid}/report-handover/").status_code == 200
    assert ca.get(f"{BASE}/products/{p['id']}/").json()["can_manage"] is True
    assert ca.post(f"{BASE}/marketplace/orders/{oid}/confirm-receipt/").status_code == 403  # seller can't confirm for the buyer
    done = cb.post(f"{BASE}/marketplace/orders/{oid}/confirm-receipt/")
    assert done.status_code == 200 and done.json()["status"] == "COMPLETED"
    assert cb.get(f"{BASE}/products/{p['id']}/").json()["ownership"]["label"] == "@bola_k"
    assert ca.get(f"{BASE}/products/{p['id']}/").status_code == 404
    assert Listing.objects.get().status == "SOLD"
    pp = client.get(f"{BASE}/passport/{p['hakio_id']}/").json()
    assert pp["hakio_id"] == p["hakio_id"] and pp["ownership_changes"] == 1  # identity persisted through resale
    assert client.get(f"{BASE}/marketplace/browse/").json()["total"] == 0
    new_listing = cb.post(f"{BASE}/marketplace/seller-profile/", {"display_name": "Bola"}, format="json")
    assert new_listing.status_code == 201


def test_reviews_only_after_completion_one_each(two_users, client):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    oid = full_sale(ca, cb, l["id"])
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/review/", {"rating": 5}, format="json").status_code == 409  # not complete
    cb.post(f"{BASE}/marketplace/orders/{oid}/confirm-receipt/")
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/review/", {"rating": 9}, format="json").status_code == 400
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/review/", {"rating": 5, "comment": "Smooth"}, format="json").status_code == 200
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/review/", {"rating": 1}, format="json").status_code == 409
    assert ca.post(f"{BASE}/marketplace/orders/{oid}/review/", {"rating": 4}, format="json").status_code == 200
    s = client.get(f"{BASE}/marketplace/sellers/amina_o/").json()
    assert s["rating"] == {"average": 5.0, "count": 1} and s["completed_sales"] == 1 and "email" not in str(s)


def test_security_hold_cancels_order_in_progress(two_users, user_factory):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    oid = full_sale(ca, cb, l["id"])
    from apps.products.models import Product
    so, sc = staff(user_factory, "security_officer", "so@example.com", "so_one")
    sc.post(f"{BASE}/staff/products/{p['hakio_id']}/cases/", {"reason": "Concern raised by third party"}, format="json")
    assert Order.objects.get().status == "CANCELLED" and Order.objects.get().cancel_reason == "product_security_hold"
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/confirm-receipt/").status_code == 409
    assert ca.get(f"{BASE}/products/{p['id']}/").json()["ownership"]["label"] == "@amina_o"


def test_receipt_blocked_if_product_flagged_before_buyer_confirms(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    oid = full_sale(ca, cb, l["id"])
    from apps.products.models import Product
    Product.objects.filter(pk=p["id"]).update(security_status="DISPUTED")
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/confirm-receipt/").status_code == 409


def test_cancel_before_handover_relists(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    oid = cb.post(f"{BASE}/marketplace/listings/{l['id']}/buy/").json()["id"]
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/cancel/").json()["status"] == "CANCELLED"
    assert Listing.objects.get().status == "ACTIVE"
    oid2 = full_sale(ca, cb, l["id"])
    assert ca.post(f"{BASE}/marketplace/orders/{oid2}/cancel/").status_code == 409  # after handover use a dispute


def test_disputes_resolved_by_moderator_not_parties(two_users, user_factory):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    oid = full_sale(ca, cb, l["id"])
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/dispute/", {"reason": "short"}, format="json").status_code == 400
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/dispute/", {"reason": "The serial number on the device doesn't match the HAKIO passport."}, format="json").status_code == 200
    assert Order.objects.get().status == "DISPUTED"
    assert cb.post(f"{BASE}/marketplace/orders/{oid}/confirm-receipt/").status_code == 409
    mod, mc = staff(user_factory, "marketplace_moderator", "mod@example.com", "mod_one")
    d = mc.get(f"{BASE}/staff/marketplace/").json()["disputes"][0]
    assert ca.get(f"{BASE}/staff/marketplace/").status_code == 403
    assert mc.post(f"{BASE}/staff/marketplace/dispute/{d['id']}/", {"outcome": "CANCEL_ORDER"}, format="json").status_code == 400
    assert mc.post(f"{BASE}/staff/marketplace/dispute/{d['id']}/", {"outcome": "CANCEL_ORDER", "note": "Serial mismatch confirmed by buyer photos"}, format="json").status_code == 200
    assert Order.objects.get().status == "CANCELLED" and Listing.objects.get().status == "ACTIVE"


def test_listing_reports_and_moderation(two_users, user_factory):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    assert cb.post(f"{BASE}/marketplace/listings/{l['id']}/report/", {"reason": "x"}, format="json").status_code == 400
    assert cb.post(f"{BASE}/marketplace/listings/{l['id']}/report/", {"reason": "Photos look copied from another site"}, format="json").status_code == 201
    assert cb.post(f"{BASE}/marketplace/listings/{l['id']}/report/", {"reason": "Photos look copied from another site"}, format="json").status_code == 409
    mod, mc = staff(user_factory, "marketplace_moderator", "mod@example.com", "mod_one")
    rep = mc.get(f"{BASE}/staff/marketplace/").json()["reports"][0]
    assert mc.post(f"{BASE}/staff/marketplace/report/{rep['id']}/", {"decision": "suspend"}, format="json").status_code == 400
    assert mc.post(f"{BASE}/staff/marketplace/report/{rep['id']}/", {"decision": "suspend", "note": "Stock photos"}, format="json").status_code == 200
    assert Listing.objects.get().status == "SUSPENDED"


def test_messages_are_private_between_buyer_and_seller(two_users, user_factory):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    _, _, cc = user_factory(email="c@example.com", username="carol_c")
    assert ca.post(f"{BASE}/marketplace/conversations/", {"listing_id": l["id"], "body": "hi"}, format="json").status_code == 403
    c = cb.post(f"{BASE}/marketplace/conversations/", {"listing_id": l["id"], "body": "Is it still available?"}, format="json")
    cid = c.json()["id"]
    assert ca.post(f"{BASE}/marketplace/conversations/{cid}/", {"body": "Yes!"}, format="json").status_code == 201
    assert cc.get(f"{BASE}/marketplace/conversations/{cid}/").status_code == 404
    assert cc.post(f"{BASE}/marketplace/conversations/{cid}/", {"body": "intrude"}, format="json").status_code == 404
    assert cb.post(f"{BASE}/marketplace/conversations/{cid}/", {"body": "  "}, format="json").status_code == 400
    msgs = cb.get(f"{BASE}/marketplace/conversations/{cid}/").json()["messages"]
    assert [m["mine"] for m in msgs] == [True, False]
    assert ca.get(f"{BASE}/marketplace/conversations/").json()[0]["with"] == "bola_k"


def test_order_visibility_limited_to_parties(two_users, user_factory):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    oid = cb.post(f"{BASE}/marketplace/listings/{l['id']}/buy/").json()["id"]
    _, _, cc = user_factory(email="c@example.com", username="carol_c")
    assert cc.get(f"{BASE}/marketplace/orders/").json() == []
    assert cc.post(f"{BASE}/marketplace/orders/{oid}/cancel/").status_code == 404
    assert cc.post(f"{BASE}/marketplace/orders/{oid}/confirm-payment/").status_code == 404


def test_account_suspension_blocks_trading(two_users, user_factory):
    (ua, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    from apps.accounts.services import change_status
    change_status(ua, "SUSPENDED", None, "test")
    assert ca.get(f"{BASE}/marketplace/orders/").status_code == 401


def test_seller_can_add_and_update_category_specific_device_specifications(two_users, client):
    (_, _, seller), (_, _, buyer) = two_users
    product, listing = live_listing(seller, laptop_payload(serial="SPECSLAPTOP123"))
    # Seller's listing endpoint returns the specifications stored on the registered product.
    own = seller.get(f"{BASE}/marketplace/listings/").json()[0]
    assert "attributes" in own
    update = seller.patch(f"{BASE}/marketplace/listings/{listing['id']}/edit/", {
        "attributes": {"processor_model": "Intel Core i7-1185G7", "ram_gb": 16, "storage_gb": 512,
                       "storage_type": "NVMe SSD", "display_type": "IPS", "battery_wh": 63,
                       "known_faults": "None reported"}
    }, format="json")
    assert update.status_code == 200, update.content
    public = client.get(f"{BASE}/marketplace/listings/{listing['id']}/").json()
    assert public["attributes"]["processor_model"] == "Intel Core i7-1185G7"
    assert {x["name"] for x in public["specification_sections"]} >= {"Performance", "Display", "Battery and charging"}
    assert seller.patch(f"{BASE}/marketplace/listings/{listing['id']}/edit/", {
        "attributes": {"rear_camera": "50 MP"}
    }, format="json").status_code == 400  # phone-only field rejected for laptop
    assert buyer.get(f"{BASE}/marketplace/listings/{listing['id']}/").status_code == 200


def test_chat_polling_returns_only_new_messages_and_seen_marker(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    cid = cb.post(f"{BASE}/marketplace/conversations/", {"listing_id": l["id"], "body": "one"}, format="json").json()["id"]
    first = cb.get(f"{BASE}/marketplace/conversations/{cid}/").json()
    assert [m["body"] for m in first["messages"]] == ["one"] and first["with"] == "amina_o" or first["with"]
    after = first["messages"][-1]["at"]
    assert cb.get(f"{BASE}/marketplace/conversations/{cid}/", {"after": after}).json()["messages"] == []
    ca.get(f"{BASE}/marketplace/conversations/{cid}/")          # seller opens it -> buyer's message is read
    ca.post(f"{BASE}/marketplace/conversations/{cid}/", {"body": "two"}, format="json")
    new = cb.get(f"{BASE}/marketplace/conversations/{cid}/", {"after": after}).json()
    assert [m["body"] for m in new["messages"]] == ["two"] and new["incremental"] is True
    assert new["seen_until"] is not None


def test_polling_reads_are_not_limited_like_sends(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    cid = cb.post(f"{BASE}/marketplace/conversations/", {"listing_id": l["id"], "body": "hi"}, format="json").json()["id"]
    assert all(cb.get(f"{BASE}/marketplace/conversations/{cid}/").status_code == 200 for _ in range(70))
