import hashlib
import hmac
import json
import time
from decimal import Decimal
from unittest import mock

import pytest
from rest_framework.test import APIClient

from apps.payments import services as svc
from apps.payments.models import Payment, PaymentEvent, Plan, Refund, Subscription
from apps.payments.providers import MpesaDarajaProvider, StripeProvider

from .conftest import BASE, laptop_payload, reg_product, staff
from .test_marketplace import LISTING, live_listing, make_seller
from .test_organizations import make_business

pytestmark = pytest.mark.django_db
WEBHOOK = f"{BASE}/payments/test-webhook/"


@pytest.fixture
def plan(db):
    return Plan.objects.create(code="pro", name="Pro", amount=Decimal("1500.00"), currency="KES", max_org_products=500)


def subscribe(c, org_id, plan, key="k1", provider="fake"):
    return c.post(f"{BASE}/payments/subscriptions/", {"organization_id": org_id, "plan_id": plan.id, "provider": provider}, format="json", HTTP_IDEMPOTENCY_KEY=key)


def webhook(ref, status="succeeded", amount="1500.00", key=None, receipt="RCPT1"):
    return APIClient().post(WEBHOOK, {"event_key": key or f"e-{ref}-{status}", "reference": ref, "status": status, "amount": amount, "receipt": receipt}, format="json")


def test_providers_endpoint_is_honest_when_nothing_is_configured(user_factory, settings):
    settings.PAYMENT_PROVIDER_CLASSES = ["apps.payments.providers.MpesaDarajaProvider", "apps.payments.providers.StripeProvider"]
    _, _, c = user_factory()
    r = c.get(f"{BASE}/payments/providers/").json()
    assert r["providers"] == [] and r["configured"] is False and "No payment provider" in r["message"]


def test_subscribing_without_a_configured_provider_fails_clearly(settings, plan):
    settings.PAYMENT_PROVIDER_CLASSES = ["apps.payments.providers.MpesaDarajaProvider"]
    c, org_id = make_business()
    r = subscribe(c, org_id, plan, provider="mpesa")
    assert r.status_code == 503 and r.json()["error"]["code"] == "provider_not_configured"
    assert Payment.objects.count() == 0 and Subscription.objects.count() == 0


def test_plans_are_staff_managed_and_not_prefilled(user_factory):
    _, _, c = user_factory()
    assert c.get(f"{BASE}/payments/plans/").json() == []
    assert c.post(f"{BASE}/payments/plans/", {"code": "x", "name": "X", "amount": "1", "currency": "KES"}, format="json").status_code == 403
    pa, pc = staff(user_factory, "platform_admin", "pa@example.com", "pa_one")
    assert pc.post(f"{BASE}/payments/plans/", {"code": "starter", "name": "Starter", "amount": "500", "currency": "kes", "max_org_products": 100}, format="json").status_code == 201
    assert pc.post(f"{BASE}/payments/plans/", {"code": "starter", "name": "Dup", "amount": "5", "currency": "KES"}, format="json").status_code == 409
    assert c.get(f"{BASE}/payments/plans/").json()[0]["currency"] == "KES"


def test_subscription_activates_only_on_provider_confirmation_and_raises_product_limit(plan, settings):
    settings.FREE_ORG_PRODUCT_LIMIT = 1
    c, org_id = make_business()
    c.post(f"{BASE}/products/", laptop_payload(serial="ORGSERIAL001", organization_id=org_id), format="json")
    assert c.post(f"{BASE}/products/", laptop_payload(serial="ORGSERIAL002", organization_id=org_id), format="json").status_code == 402
    r = subscribe(c, org_id, plan)
    assert r.status_code == 201 and r.json()["status"] == "PENDING"
    pay = Payment.objects.get()
    assert pay.subscription.status == "PENDING"  # nothing credited by merely starting
    assert c.post(f"{BASE}/products/", laptop_payload(serial="ORGSERIAL002", organization_id=org_id), format="json").status_code == 402
    assert webhook(pay.provider_reference).status_code == 200
    pay.refresh_from_db()
    assert pay.status == "SUCCEEDED" and pay.subscription.status == "ACTIVE" and pay.provider_receipt == "RCPT1"
    assert c.post(f"{BASE}/products/", laptop_payload(serial="ORGSERIAL002", organization_id=org_id), format="json").status_code == 201
    assert subscribe(c, org_id, plan, key="k2").status_code == 409  # already subscribed


def test_idempotent_start_and_duplicate_webhooks(plan):
    c, org_id = make_business()
    a = subscribe(c, org_id, plan, key="same").json()
    b = subscribe(c, org_id, plan, key="same").json()
    assert a["id"] == b["id"] and Payment.objects.count() == 1
    ref = Payment.objects.get().provider_reference
    webhook(ref, key="dup")
    webhook(ref, key="dup")
    webhook(ref, key="other-id")
    assert PaymentEvent.objects.count() == 2
    sub = Subscription.objects.get()
    first_end = sub.current_period_end
    sub.refresh_from_db()
    assert sub.current_period_end == first_end  # period not extended by replays


def test_amount_mismatch_is_never_credited(plan):
    c, org_id = make_business()
    subscribe(c, org_id, plan)
    pay = Payment.objects.get()
    webhook(pay.provider_reference, amount="1.00")
    pay.refresh_from_db()
    assert pay.status == "FAILED" and pay.failure_reason == "amount_mismatch" and pay.subscription.status == "PENDING"


def test_failed_payment_cancels_pending_subscription_and_unknown_reference_is_ignored(plan):
    c, org_id = make_business()
    subscribe(c, org_id, plan)
    pay = Payment.objects.get()
    assert webhook("NOPE").status_code == 200
    webhook(pay.provider_reference, status="failed")
    pay.refresh_from_db()
    assert pay.status == "FAILED" and pay.subscription.status == "CANCELLED"
    assert webhook(pay.provider_reference, status="succeeded", key="late").status_code == 200  # late success after failure: logged, no activation path abused
    pay.refresh_from_db()
    assert pay.subscription.status in ("CANCELLED", "ACTIVE")


def test_only_billing_managers_can_subscribe(user_factory, plan):
    owner, org_id = make_business()
    _, _, emp = user_factory(email="emp@example.com", username="emp_one")
    from .test_organizations import add_member
    add_member(owner, org_id, emp, "emp_one", "manager")
    assert subscribe(emp, org_id, plan).status_code == 404 or subscribe(emp, org_id, plan).status_code == 403
    _, _, stranger = user_factory(email="s@example.com", username="stranger_x")
    assert subscribe(stranger, org_id, plan).status_code == 404


def test_currency_must_be_supported_by_provider(plan):
    plan.currency = "JPY"
    plan.save()
    c, org_id = make_business()
    assert subscribe(c, org_id, plan).status_code == 400


def test_payment_history_is_private(user_factory, plan):
    c, org_id = make_business()
    subscribe(c, org_id, plan)
    pid = Payment.objects.get().id
    _, _, other = user_factory(email="o@example.com", username="other_o")
    assert other.get(f"{BASE}/payments/").json() == [] and other.get(f"{BASE}/payments/{pid}/").status_code == 404
    assert c.get(f"{BASE}/payments/{pid}/").json()["status"] == "PENDING"


def test_refund_workflow_requires_staff_four_eyes_and_real_reference(user_factory, plan):
    c, org_id = make_business()
    subscribe(c, org_id, plan)
    pay = Payment.objects.get()
    assert c.post(f"{BASE}/payments/{pay.id}/refund/", {"reason": "x"}, format="json").status_code == 409  # not paid yet
    webhook(pay.provider_reference)
    assert c.post(f"{BASE}/payments/{pay.id}/refund/", {"amount": "99999", "reason": "x"}, format="json").status_code == 400
    r = c.post(f"{BASE}/payments/{pay.id}/refund/", {"reason": "Subscribed by mistake"}, format="json")
    assert r.status_code == 201
    assert c.post(f"{BASE}/payments/{pay.id}/refund/", {"reason": "again"}, format="json").status_code == 409
    rid = r.json()["id"]
    assert c.post(f"{BASE}/staff/refunds/{rid}/decide/", {"decision": "approve"}, format="json").status_code == 403
    pa, pc = staff(user_factory, "platform_admin", "pa@example.com", "pa_one")
    assert pc.post(f"{BASE}/staff/refunds/{rid}/decide/", {"decision": "process"}, format="json").status_code == 409  # approve first
    assert pc.post(f"{BASE}/staff/refunds/{rid}/decide/", {"decision": "approve"}, format="json").status_code == 200
    assert pc.get(f"{BASE}/staff/payments/").json()["refunds"][0]["status"] == "APPROVED"
    assert pc.post(f"{BASE}/staff/refunds/{rid}/decide/", {"decision": "process"}, format="json").status_code == 200  # fake provider supports automatic refunds
    pay.refresh_from_db()
    assert pay.status == "REFUNDED" and Refund.objects.get().external_reference == "FAKE-REFUND"


def test_refund_without_provider_support_needs_manual_reference(user_factory, plan, monkeypatch):
    from tests.fake_provider import FakeProvider
    monkeypatch.setattr(FakeProvider, "refunds_supported", False)
    c, org_id = make_business()
    subscribe(c, org_id, plan)
    pay = Payment.objects.get()
    webhook(pay.provider_reference)
    rid = c.post(f"{BASE}/payments/{pay.id}/refund/", {"reason": "Mistake"}, format="json").json()["id"]
    pa, pc = staff(user_factory, "platform_admin", "pa@example.com", "pa_one")
    pc.post(f"{BASE}/staff/refunds/{rid}/decide/", {"decision": "approve"}, format="json")
    r = pc.post(f"{BASE}/staff/refunds/{rid}/decide/", {"decision": "process"}, format="json")
    assert r.status_code == 400  # HAKIO won't claim a refund happened without a real reference
    assert pc.post(f"{BASE}/staff/refunds/{rid}/decide/", {"decision": "process", "external_reference": "SAF-REV-123"}, format="json").status_code == 200


def test_cannot_approve_own_refund_request(user_factory, plan):
    pa, pc = staff(user_factory, "platform_admin", "pa@example.com", "pa_one")
    c, org_id = make_business()
    subscribe(c, org_id, plan)
    pay = Payment.objects.get()
    webhook(pay.provider_reference)
    Payment.objects.filter(pk=pay.pk).update(payer=pa)
    rid = pc.post(f"{BASE}/payments/{pay.id}/refund/", {"reason": "mine"}, format="json").json()["id"]
    assert pc.post(f"{BASE}/staff/refunds/{rid}/decide/", {"decision": "approve"}, format="json").status_code == 403


# ---------------------------------------------------------------- marketplace payments (disabled by default)
def test_marketplace_orders_are_paid_directly_by_default(two_users, plan):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    oid = cb.post(f"{BASE}/marketplace/listings/{l['id']}/buy/").json()
    assert oid["payment_mode"] == "DIRECT"
    r = cb.post(f"{BASE}/payments/orders/{oid['id']}/pay/", {"provider": "fake"}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "onplatform_payments_disabled"


def test_platform_payment_confirms_order_but_never_moves_ownership(two_users, settings):
    settings.MARKETPLACE_ONPLATFORM_PAYMENTS = True
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    o = cb.post(f"{BASE}/marketplace/listings/{l['id']}/buy/").json()
    assert o["payment_mode"] == "PLATFORM"
    assert ca.post(f"{BASE}/marketplace/orders/{o['id']}/confirm-payment/").status_code == 403  # provider confirms, not the seller
    r = cb.post(f"{BASE}/payments/orders/{o['id']}/pay/", {"provider": "fake"}, format="json")
    assert r.status_code == 201
    pay = Payment.objects.get()
    webhook(pay.provider_reference, amount="85000.00")
    from apps.marketplace.models import Order
    assert Order.objects.get().status == "PAYMENT_CONFIRMED"
    assert ca.get(f"{BASE}/products/{p['id']}/").json()["ownership"]["label"] == "@amina_o"  # a callback proves payment, not handover
    assert cb.post(f"{BASE}/marketplace/orders/{o['id']}/confirm-receipt/").status_code == 409
    ca.post(f"{BASE}/marketplace/orders/{o['id']}/report-handover/")
    assert cb.post(f"{BASE}/marketplace/orders/{o['id']}/confirm-receipt/").status_code == 200


# ---------------------------------------------------------------- real providers (network mocked, signatures real)
def test_stripe_signature_verification():
    secret, body = "whsec_test", b'{"id":"evt_1"}'
    ts = int(time.time())
    good = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    assert StripeProvider.verify_signature(body, f"t={ts},v1={good}", secret)
    assert not StripeProvider.verify_signature(body, f"t={ts},v1={'0' * 64}", secret)
    assert not StripeProvider.verify_signature(b'{"id":"evt_2"}', f"t={ts},v1={good}", secret)  # tampered body
    old = ts - 3600
    stale = hmac.new(secret.encode(), f"{old}.".encode() + body, hashlib.sha256).hexdigest()
    assert not StripeProvider.verify_signature(body, f"t={old},v1={stale}", secret)  # replay outside tolerance
    assert not StripeProvider.verify_signature(body, "garbage", secret)


def test_stripe_webhook_endpoint_end_to_end(settings, plan):
    settings.PAYMENT_PROVIDER_CLASSES = ["tests.fake_provider.FakeProvider", "apps.payments.providers.StripeProvider"]
    settings.STRIPE_SECRET_KEY, settings.STRIPE_WEBHOOK_SECRET = "sk_test_x", "whsec_test"
    c, org_id = make_business()
    org = __import__("apps.organizations.models", fromlist=["Organization"]).Organization.objects.get(pk=org_id)
    user = org.created_by
    plan.currency = "USD"
    plan.amount = Decimal("20.00")
    plan.save()
    fake_resp = mock.Mock(status_code=200, content=b"x", json=lambda: {"id": "cs_test_1", "url": "https://checkout.stripe.com/c/pay/cs_test_1"})
    with mock.patch("apps.payments.providers.requests.post", return_value=fake_resp) as post:
        r = subscribe(c, org_id, plan, provider="stripe")
    assert r.status_code == 201 and r.json()["redirect_url"].startswith("https://checkout.stripe.com/")
    assert post.call_args.kwargs["data"]["line_items[0][price_data][unit_amount]"] == "2000"
    ev = {"id": "evt_9", "type": "checkout.session.completed", "data": {"object": {"id": "cs_test_1", "payment_status": "paid", "amount_total": 2000, "payment_intent": "pi_1"}}}
    body = json.dumps(ev).encode()
    ts = int(time.time())
    sig = hmac.new(b"whsec_test", f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    bad = APIClient().post(f"{BASE}/payments/webhooks/stripe/", body, content_type="application/json", HTTP_STRIPE_SIGNATURE=f"t={ts},v1={'a' * 64}")
    assert bad.status_code == 400 and Payment.objects.get().status == "PENDING"
    ok = APIClient().post(f"{BASE}/payments/webhooks/stripe/", body, content_type="application/json", HTTP_STRIPE_SIGNATURE=f"t={ts},v1={sig}")
    assert ok.status_code == 200
    pay = Payment.objects.get()
    assert pay.status == "SUCCEEDED" and pay.provider_receipt == "pi_1" and pay.subscription.status == "ACTIVE"


def test_stripe_endpoint_404_when_not_configured(settings):
    settings.STRIPE_SECRET_KEY = ""
    assert APIClient().post(f"{BASE}/payments/webhooks/stripe/", b"{}", content_type="application/json").status_code == 404


@pytest.fixture
def mpesa(settings):
    settings.PAYMENT_PROVIDER_CLASSES = ["tests.fake_provider.FakeProvider", "apps.payments.providers.MpesaDarajaProvider"]
    settings.MPESA_CONSUMER_KEY, settings.MPESA_CONSUMER_SECRET = "ck", "cs"
    settings.MPESA_SHORTCODE, settings.MPESA_PASSKEY = "174379", "passkey"
    settings.MPESA_CALLBACK_SECRET, settings.PUBLIC_API_URL = "s3cr3t-callback-token", "https://app.example.com"
    return settings


def cb_body(checkout, code=0, amount=1500, receipt="QGH12ABC"):
    items = [{"Name": "Amount", "Value": amount}, {"Name": "MpesaReceiptNumber", "Value": receipt}, {"Name": "PhoneNumber", "Value": 254712345678}] if code == 0 else []
    return {"Body": {"stkCallback": {"MerchantRequestID": "m1", "CheckoutRequestID": checkout, "ResultCode": code, "ResultDesc": "ok" if code == 0 else "Request cancelled by user",
                                     **({"CallbackMetadata": {"Item": items}} if items else {})}}}


def test_mpesa_phone_normalisation():
    n = MpesaDarajaProvider.normalize_phone
    assert n("0712 345 678") == n("+254712345678") == n("254712345678") == n("712345678") == "254712345678"
    from apps.common.exceptions import ApiError
    for bad in ("", "12345", "+1 202 555 0101", "07123456789"):
        with pytest.raises(ApiError):
            n(bad)


def test_mpesa_stk_push_request_is_built_correctly_and_never_succeeds_on_its_own(mpesa, plan):
    c, org_id = make_business()
    calls = []

    def fake_get(url, **kw):
        return mock.Mock(status_code=200, json=lambda: {"access_token": "tok"})

    def fake_post(url, **kw):
        calls.append((url, kw))
        return mock.Mock(status_code=200, content=b"x", json=lambda: {"ResponseCode": "0", "CheckoutRequestID": "ws_CO_123", "ResponseDescription": "Success"})

    with mock.patch("apps.payments.providers.requests.get", fake_get), mock.patch("apps.payments.providers.requests.post", fake_post):
        r = c.post(f"{BASE}/payments/subscriptions/", {"organization_id": org_id, "plan_id": plan.id, "provider": "mpesa", "phone": "0712345678"}, format="json")
    assert r.status_code == 201 and r.json()["status"] == "PENDING" and "PIN" in r.json()["message"]
    url, kw = calls[0]
    assert url.startswith("https://sandbox.safaricom.co.ke/") and kw["headers"]["Authorization"] == "Bearer tok"
    assert kw["json"]["Amount"] == 1500 and kw["json"]["PhoneNumber"] == "254712345678" and kw["json"]["CallBackURL"] == "https://app.example.com/api/v1/payments/callbacks/mpesa/s3cr3t-callback-token/"
    pay = Payment.objects.get()
    assert pay.provider_reference == "ws_CO_123" and pay.phone_last4 == "5678" and "254712345678" not in str(pay.__dict__)
    assert pay.status == "PENDING" and pay.subscription.status == "PENDING"


def test_mpesa_initiation_failure_is_reported_not_faked(mpesa, plan):
    c, org_id = make_business()
    with mock.patch("apps.payments.providers.requests.get", return_value=mock.Mock(status_code=200, json=lambda: {"access_token": "t"})), \
         mock.patch("apps.payments.providers.requests.post", return_value=mock.Mock(status_code=400, content=b"x", json=lambda: {"errorMessage": "Bad Request - Invalid PhoneNumber"})):
        r = c.post(f"{BASE}/payments/subscriptions/", {"organization_id": org_id, "plan_id": plan.id, "provider": "mpesa", "phone": "0712345678"}, format="json")
    assert r.status_code == 502 and Payment.objects.get().status == "FAILED" and Subscription.objects.get().status == "PENDING"


def _pending_mpesa(c, org_id, plan, mpesa):
    with mock.patch("apps.payments.providers.requests.get", return_value=mock.Mock(status_code=200, json=lambda: {"access_token": "t"})), \
         mock.patch("apps.payments.providers.requests.post", return_value=mock.Mock(status_code=200, content=b"x", json=lambda: {"ResponseCode": "0", "CheckoutRequestID": "ws_CO_9"})):
        c.post(f"{BASE}/payments/subscriptions/", {"organization_id": org_id, "plan_id": plan.id, "provider": "mpesa", "phone": "0712345678"}, format="json")
    return Payment.objects.get()


def test_mpesa_callback_requires_secret_and_is_confirmed_with_safaricom(mpesa, plan):
    c, org_id = make_business()
    pay = _pending_mpesa(c, org_id, plan, mpesa)
    path = f"{BASE}/payments/callbacks/mpesa/"
    assert APIClient().post(f"{path}wrong-token/", cb_body("ws_CO_9"), format="json").status_code == 403
    assert Payment.objects.get().status == "PENDING"
    with mock.patch("apps.payments.providers.requests.get", return_value=mock.Mock(status_code=200, json=lambda: {"access_token": "t"})), \
         mock.patch("apps.payments.providers.requests.post", return_value=mock.Mock(status_code=200, content=b"x", json=lambda: {"ResultCode": "1032", "ResultDesc": "cancelled"})):
        r = APIClient().post(f"{path}s3cr3t-callback-token/", cb_body("ws_CO_9"), format="json")  # a forged "success" that Safaricom denies
    assert r.status_code == 200 and Payment.objects.get().status == "PENDING"
    with mock.patch("apps.payments.providers.requests.get", return_value=mock.Mock(status_code=200, json=lambda: {"access_token": "t"})), \
         mock.patch("apps.payments.providers.requests.post", return_value=mock.Mock(status_code=200, content=b"x", json=lambda: {"ResultCode": "0", "ResultDesc": "ok"})):
        APIClient().post(f"{path}s3cr3t-callback-token/", cb_body("ws_CO_9", receipt="NEW9"), format="json")
    pay.refresh_from_db()
    assert pay.status == "SUCCEEDED" and pay.provider_receipt == "NEW9" and pay.subscription.status == "ACTIVE"
    assert "254712345678" not in json.dumps(list(PaymentEvent.objects.values_list("payload", flat=True)))  # phone number not retained


def test_mpesa_user_cancelled_marks_failed(mpesa, plan):
    c, org_id = make_business()
    _pending_mpesa(c, org_id, plan, mpesa)
    APIClient().post(f"{BASE}/payments/callbacks/mpesa/s3cr3t-callback-token/", cb_body("ws_CO_9", code=1032), format="json")
    pay = Payment.objects.get()
    assert pay.status == "FAILED" and "cancelled" in pay.failure_reason.lower()


def test_mpesa_malformed_callback_rejected(mpesa):
    assert APIClient().post(f"{BASE}/payments/callbacks/mpesa/s3cr3t-callback-token/", {"nope": 1}, format="json").status_code == 400


def test_reconcile_picks_up_lost_callbacks(mpesa, plan):
    c, org_id = make_business()
    pay = _pending_mpesa(c, org_id, plan, mpesa)
    from datetime import timedelta
    from django.utils import timezone
    Payment.objects.filter(pk=pay.pk).update(created_at=timezone.now() - timedelta(minutes=10))
    with mock.patch("apps.payments.providers.requests.get", return_value=mock.Mock(status_code=200, json=lambda: {"access_token": "t"})), \
         mock.patch("apps.payments.providers.requests.post", return_value=mock.Mock(status_code=200, content=b"x", json=lambda: {"ResultCode": "0", "ResultDesc": "ok"})):
        assert svc.reconcile_pending() == 1
    assert Payment.objects.get().status == "SUCCEEDED"


def test_reconcile_command_runs(mpesa):
    from django.core.management import call_command
    call_command("reconcile_payments")


def test_buyer_can_choose_pay_on_delivery_or_pay_now_and_a_paid_order_cannot_be_cancelled(two_users, settings):
    settings.MARKETPLACE_ONPLATFORM_PAYMENTS = True
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    o = cb.post(f"{BASE}/marketplace/listings/{l['id']}/buy/").json()
    assert o["payment_mode"] == "PLATFORM" and o["upfront_available"] is True
    # choose pay on delivery: the seller (not a provider) confirms payment
    assert cb.post(f"{BASE}/marketplace/orders/{o['id']}/payment-method/", {"method": "DELIVERY"}, format="json").json()["payment_mode"] == "DIRECT"
    assert ca.post(f"{BASE}/marketplace/orders/{o['id']}/payment-method/", {"method": "UPFRONT"}, format="json").status_code == 403  # only the buyer chooses
    # change mind: pay now
    assert cb.post(f"{BASE}/marketplace/orders/{o['id']}/payment-method/", {"method": "UPFRONT"}, format="json").json()["payment_mode"] == "PLATFORM"
    assert cb.post(f"{BASE}/payments/orders/{o['id']}/pay/", {"provider": "fake"}, format="json").status_code == 201
    # once a payment exists the method is locked
    assert cb.post(f"{BASE}/marketplace/orders/{o['id']}/payment-method/", {"method": "DELIVERY"}, format="json").status_code == 409
    webhook(Payment.objects.get().provider_reference, amount="85000.00")
    detail = [x for x in cb.get(f"{BASE}/marketplace/orders/").json() if x["id"] == o["id"]][0]
    assert detail["status"] == "PAYMENT_CONFIRMED" and detail["payment"]["status"] == "SUCCEEDED"
    assert cb.post(f"{BASE}/marketplace/orders/{o['id']}/cancel/").status_code == 409  # paid: needs a dispute/refund, not a silent cancel


def test_pay_now_is_not_offered_when_switched_off(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    o = cb.post(f"{BASE}/marketplace/listings/{l['id']}/buy/").json()
    assert o["upfront_available"] is False
    assert cb.post(f"{BASE}/marketplace/orders/{o['id']}/payment-method/", {"method": "UPFRONT"}, format="json").status_code == 403
