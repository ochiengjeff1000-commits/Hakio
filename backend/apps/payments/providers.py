"""Payment providers. A provider is *enabled* only when its credentials are configured. Nothing here pretends
to succeed: an unconfigured provider refuses, and a payment is only ever marked SUCCEEDED from a provider
confirmation that has been authenticated (M-Pesa: secret callback path + STK query; Stripe: signed webhook)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from decimal import Decimal

import requests
from django.conf import settings
from django.utils.module_loading import import_string

from apps.common.exceptions import ApiError


@dataclass
class ProviderResult:
    reference: str
    pending: bool = True
    redirect_url: str | None = None
    message: str = ""


class ProviderError(Exception):
    pass


class BaseProvider:
    code = "base"
    label = "Base"
    currencies: set[str] = set()
    needs_phone = False
    refunds_supported = False

    def is_configured(self) -> bool:  # pragma: no cover - interface
        raise NotImplementedError

    def initiate(self, payment, *, phone=None, return_url=None) -> ProviderResult:  # pragma: no cover
        raise NotImplementedError

    def parse_webhook(self, request, token=None) -> dict:  # pragma: no cover
        raise NotImplementedError

    def verify(self, payment) -> dict | None:
        return None

    def refund(self, payment, amount) -> str:
        raise ProviderError("This provider can't issue refunds automatically.")


def _post(url, **kw):
    try:
        r = requests.post(url, timeout=settings.PAYMENT_HTTP_TIMEOUT, **kw)
    except requests.RequestException as exc:
        raise ProviderError(f"Network error talking to the payment provider: {exc.__class__.__name__}")
    return r


class MpesaDarajaProvider(BaseProvider):
    """Safaricom Daraja STK Push (Lipa na M-Pesa Online). Sandbox and production use the same code path.
    Requires: consumer key/secret, shortcode, passkey, a public HTTPS callback URL (PUBLIC_API_URL) and
    MPESA_CALLBACK_SECRET. You must obtain these from Safaricom (see documentation/PAYMENTS.md)."""

    code = "mpesa"
    label = "M-Pesa"
    currencies = {"KES"}
    needs_phone = True

    @property
    def base(self):
        return "https://api.safaricom.co.ke" if settings.MPESA_ENV == "production" else "https://sandbox.safaricom.co.ke"

    def is_configured(self) -> bool:
        return all([settings.MPESA_CONSUMER_KEY, settings.MPESA_CONSUMER_SECRET, settings.MPESA_SHORTCODE, settings.MPESA_PASSKEY,
                    settings.MPESA_CALLBACK_SECRET, settings.PUBLIC_API_URL])

    def _token(self):
        r = requests.get(f"{self.base}/oauth/v1/generate?grant_type=client_credentials", auth=(settings.MPESA_CONSUMER_KEY, settings.MPESA_CONSUMER_SECRET),
                         timeout=settings.PAYMENT_HTTP_TIMEOUT)
        if r.status_code != 200 or "access_token" not in r.json():
            raise ProviderError("M-Pesa rejected our credentials.")
        return r.json()["access_token"]

    @staticmethod
    def normalize_phone(phone: str) -> str:
        p = "".join(ch for ch in (phone or "") if ch.isdigit())
        if p.startswith("0") and len(p) == 10:
            p = "254" + p[1:]
        elif p.startswith("7") or p.startswith("1"):
            p = "254" + p if len(p) == 9 else p
        if not (p.startswith("254") and len(p) == 12):
            raise ApiError("validation_error", "Enter a Kenyan M-Pesa number, e.g. 0712 345 678.", 400, {"phone": ["Enter a Kenyan M-Pesa number."]})
        return p

    def _password(self):
        ts = time.strftime("%Y%m%d%H%M%S")
        return base64.b64encode(f"{settings.MPESA_SHORTCODE}{settings.MPESA_PASSKEY}{ts}".encode()).decode(), ts

    def initiate(self, payment, *, phone=None, return_url=None) -> ProviderResult:
        msisdn = self.normalize_phone(phone)
        pwd, ts = self._password()
        payload = {
            "BusinessShortCode": settings.MPESA_SHORTCODE, "Password": pwd, "Timestamp": ts,
            "TransactionType": settings.MPESA_TRANSACTION_TYPE, "Amount": int(Decimal(payment.amount).to_integral_value(rounding="ROUND_CEILING")),
            "PartyA": msisdn, "PartyB": settings.MPESA_SHORTCODE, "PhoneNumber": msisdn,
            "CallBackURL": f"{settings.PUBLIC_API_URL.rstrip('/')}/api/v1/payments/callbacks/mpesa/{settings.MPESA_CALLBACK_SECRET}/",
            "AccountReference": str(payment.id.hex)[:12], "TransactionDesc": "HAKIO"}
        r = _post(f"{self.base}/mpesa/stkpush/v1/processrequest", json=payload, headers={"Authorization": f"Bearer {self._token()}"})
        data = r.json() if r.content else {}
        if r.status_code != 200 or data.get("ResponseCode") != "0":
            raise ProviderError(data.get("errorMessage") or data.get("ResponseDescription") or "M-Pesa did not accept the request.")
        payment.phone_last4 = msisdn[-4:]
        return ProviderResult(reference=data["CheckoutRequestID"], message="Check your phone and enter your M-Pesa PIN to approve the payment.")

    def parse_webhook(self, request, token=None) -> dict:
        if not settings.MPESA_CALLBACK_SECRET or not token or not hmac.compare_digest(str(token), settings.MPESA_CALLBACK_SECRET):
            raise ApiError("forbidden", "Invalid callback.", 403)
        try:
            cb = json.loads(request.body)["Body"]["stkCallback"]
            checkout, code = cb["CheckoutRequestID"], int(cb["ResultCode"])
        except (ValueError, KeyError, TypeError):
            raise ApiError("validation_error", "Malformed callback.", 400)
        items = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
        return {"event_key": f"mpesa:{checkout}:{code}", "reference": checkout, "status": "succeeded" if code == 0 else "failed",
                "amount": items.get("Amount"), "receipt": str(items.get("MpesaReceiptNumber", "")), "reason": cb.get("ResultDesc", ""),
                "raw": {"CheckoutRequestID": checkout, "ResultCode": code, "ResultDesc": cb.get("ResultDesc", ""),
                        "Amount": items.get("Amount"), "MpesaReceiptNumber": items.get("MpesaReceiptNumber")}}  # phone number deliberately not stored

    def verify(self, payment) -> dict | None:
        """Ask Safaricom directly, so a forged callback can't credit a payment."""
        pwd, ts = self._password()
        r = _post(f"{self.base}/mpesa/stkpushquery/v1/query", headers={"Authorization": f"Bearer {self._token()}"},
                  json={"BusinessShortCode": settings.MPESA_SHORTCODE, "Password": pwd, "Timestamp": ts, "CheckoutRequestID": payment.provider_reference})
        data = r.json() if r.content else {}
        if "ResultCode" not in data:
            return None  # still processing / unknown
        return {"status": "succeeded" if str(data["ResultCode"]) == "0" else "failed", "reason": data.get("ResultDesc", "")}


class IntaSendProvider(BaseProvider):
    """IntaSend M-Pesa STK collections and MPESA-B2C seller payouts."""

    code = "intasend"
    label = "M-Pesa (IntaSend)"
    currencies = {"KES"}
    needs_phone = True
    API = "https://api.intasend.com/api/v1"

    def is_configured(self) -> bool:
        return bool(settings.INTASEND_SECRET_KEY)

    def _request(self, path, payload):
        try:
            r = _post(f"{self.API}{path}", json=payload,
                      headers={"Authorization": f"Bearer {settings.INTASEND_SECRET_KEY}", "Content-Type": "application/json"})
        except ProviderError:
            raise
        try:
            data = r.json() if r.content else {}
        except ValueError:
            data = {}
        if r.status_code not in (200, 201):
            detail = data.get("detail") or data.get("message") or data.get("error") or "IntaSend rejected the request."
            raise ProviderError(str(detail)[:250])
        return data

    @staticmethod
    def normalize_phone(phone):
        p = "".join(ch for ch in (phone or "") if ch.isdigit())
        if p.startswith("0") and len(p) == 10:
            p = "254" + p[1:]
        elif (p.startswith("7") or p.startswith("1")) and len(p) == 9:
            p = "254" + p
        if not (p.startswith("254") and len(p) == 12):
            raise ApiError("validation_error", "Enter a Kenyan M-Pesa number, e.g. 0712 345 678.", 400, {"phone": ["Enter a Kenyan M-Pesa number."]})
        return p

    def initiate(self, payment, *, phone=None, return_url=None) -> ProviderResult:
        msisdn = self.normalize_phone(phone)
        data = self._request("/payment/mpesa-stk-push/", {
            "amount": str(payment.amount), "phone_number": msisdn, "api_ref": f"hakio-{payment.id.hex}",
        })
        invoice = data.get("invoice") if isinstance(data.get("invoice"), dict) else data
        reference = invoice.get("invoice_id") or data.get("invoice_id")
        if not reference:
            raise ProviderError("IntaSend did not return a payment invoice reference.")
        payment.phone_last4 = msisdn[-4:]
        return ProviderResult(reference=str(reference), message="Check your phone and enter your M-Pesa PIN to approve the payment.")

    def verify(self, payment) -> dict | None:
        data = self._request("/payment/status/", {"invoice_id": payment.provider_reference})
        invoice = data.get("invoice") if isinstance(data.get("invoice"), dict) else data
        state = str(invoice.get("state") or "").upper()
        status = "succeeded" if state == "COMPLETE" else "failed" if state in {"FAILED", "CANCELED"} else "pending"
        return {"status": status, "amount": invoice.get("value"), "receipt": invoice.get("provider_ref", ""),
                "reason": invoice.get("failed_reason") or state, "clearing_status": str(invoice.get("clearing_status") or "").upper()}

    def send_seller_payout(self, payment, phone) -> dict:
        account = self.normalize_phone(phone)
        data = self._request("/send-money/initiate/", {
            "currency": "KES", "country": "KE", "provider": "MPESA-B2C", "requires_approval": "NO",
            "batch_reference": f"hakio-{payment.id.hex}",
            "transactions": [{"account": account, "amount": str(payment.amount), "narrative": "HAKIO marketplace sale",
                              "idempotency_key": f"hakio-payout-{payment.id.hex}"}],
        })
        tracking = data.get("tracking_id")
        if not tracking:
            raise ProviderError("IntaSend did not return a payout tracking reference.")
        return {"tracking_id": str(tracking), "file_id": str(data.get("file_id") or ""), "status_code": str(data.get("status_code") or "")}

    def verify_seller_payout(self, tracking_id) -> dict | None:
        data = self._request("/send-money/status/", {"tracking_id": tracking_id})
        items = data.get("transactions") or []
        batch_code = str(data.get("status_code") or "").upper()
        codes = {str(item.get("status_code") or "").upper() for item in items if isinstance(item, dict)}
        if batch_code in {"BF102", "BF105", "BF107", "BE111"}:
            status = "failed"
        elif "TS100" in codes and not (codes - {"TS100"}):
            status = "succeeded"
        elif codes & {"TF103", "TF105", "TF106", "TC108"}:
            status = "failed"
        else:
            status = "pending"
        receipt = next((str(item.get("provider_reference") or "") for item in items if item.get("provider_reference")), "")
        return {"status": status, "receipt": receipt, "reason": str(data.get("status") or data.get("status_code") or "")}


class StripeProvider(BaseProvider):
    """Stripe Checkout (hosted page) for international cards. Webhook signature is verified (HMAC-SHA256)."""

    code = "stripe"
    label = "Card (Stripe)"
    currencies = {"USD", "EUR", "GBP", "KES", "ZAR", "NGN"}
    refunds_supported = True
    API = "https://api.stripe.com/v1"

    def is_configured(self) -> bool:
        return bool(settings.STRIPE_SECRET_KEY and settings.STRIPE_WEBHOOK_SECRET)

    def _auth(self):
        return (settings.STRIPE_SECRET_KEY, "")

    def initiate(self, payment, *, phone=None, return_url=None) -> ProviderResult:
        base = (return_url or settings.FRONTEND_URL).rstrip("/")
        minor = int((Decimal(payment.amount) * 100).to_integral_value())
        data = {"mode": "payment", "success_url": f"{base}/app/billing?paid={payment.id}", "cancel_url": f"{base}/app/billing?cancelled={payment.id}",
                "client_reference_id": str(payment.id), "line_items[0][quantity]": "1", "line_items[0][price_data][currency]": payment.currency.lower(),
                "line_items[0][price_data][unit_amount]": str(minor), "line_items[0][price_data][product_data][name]": "HAKIO",
                "payment_intent_data[metadata][payment_id]": str(payment.id), "metadata[payment_id]": str(payment.id)}
        r = _post(f"{self.API}/checkout/sessions", data=data, auth=self._auth(), headers={"Idempotency-Key": str(payment.id)})
        body = r.json() if r.content else {}
        if r.status_code != 200:
            raise ProviderError(body.get("error", {}).get("message", "Stripe rejected the request."))
        return ProviderResult(reference=body["id"], redirect_url=body["url"], message="Continue on Stripe's secure page to pay.")

    @staticmethod
    def verify_signature(payload: bytes, header: str, secret: str, tolerance=300, now=None) -> bool:
        try:
            parts = dict(p.split("=", 1) for p in header.split(","))
            ts, sig = int(parts["t"]), parts["v1"]
        except (ValueError, KeyError):
            return False
        if abs((now or time.time()) - ts) > tolerance:
            return False
        expected = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, sig)

    def parse_webhook(self, request, token=None) -> dict:
        if not self.verify_signature(request.body, request.headers.get("Stripe-Signature", ""), settings.STRIPE_WEBHOOK_SECRET):
            raise ApiError("forbidden", "Invalid signature.", 400)
        ev = json.loads(request.body)
        obj = ev.get("data", {}).get("object", {})
        if ev.get("type") not in ("checkout.session.completed", "checkout.session.async_payment_succeeded", "checkout.session.async_payment_failed", "checkout.session.expired"):
            return {"event_key": f"stripe:{ev.get('id')}", "reference": obj.get("id", ""), "status": "ignored", "raw": {"type": ev.get("type")}}
        paid = obj.get("payment_status") == "paid" and ev["type"] != "checkout.session.async_payment_failed"
        return {"event_key": f"stripe:{ev['id']}", "reference": obj.get("id", ""), "status": "succeeded" if paid else "failed" if ev["type"] != "checkout.session.completed" else "pending",
                "amount": Decimal(obj.get("amount_total", 0)) / 100, "receipt": str(obj.get("payment_intent") or ""), "reason": ev["type"],
                "raw": {"type": ev["type"], "id": ev["id"], "session": obj.get("id"), "amount_total": obj.get("amount_total"), "payment_status": obj.get("payment_status")}}

    def refund(self, payment, amount) -> str:
        r = _post(f"{self.API}/refunds", data={"payment_intent": payment.provider_receipt, "amount": str(int((Decimal(amount) * 100).to_integral_value()))},
                  auth=self._auth(), headers={"Idempotency-Key": f"refund-{payment.id}"})
        body = r.json() if r.content else {}
        if r.status_code != 200:
            raise ProviderError(body.get("error", {}).get("message", "Stripe rejected the refund."))
        return body["id"]


def all_providers() -> dict[str, BaseProvider]:
    out = {}
    for path in settings.PAYMENT_PROVIDER_CLASSES:
        p = import_string(path)()
        out[p.code] = p
    return out


def enabled_providers() -> dict[str, BaseProvider]:
    return {c: p for c, p in all_providers().items() if p.is_configured()}


def get_provider(code: str) -> BaseProvider:
    p = enabled_providers().get(code)
    if not p:
        raise ApiError("provider_not_configured", "This payment method isn't available right now.", 503)
    return p
