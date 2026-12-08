"""TEST-ONLY provider. It never talks to a network and is only enabled by config/settings_test.py."""
from apps.payments.providers import BaseProvider, ProviderResult


class FakeProvider(BaseProvider):
    code = "fake"
    label = "Test provider"
    currencies = {"KES", "USD"}
    next_result = ProviderResult(reference="FAKE-REF-1", pending=True)
    refunds_supported = True

    def is_configured(self):
        return True

    def initiate(self, payment, *, phone=None, return_url=None):
        return ProviderResult(reference=f"FAKE-{payment.id.hex[:10]}", pending=True, redirect_url=None, message="Test prompt sent")

    def parse_webhook(self, request, token=None):
        import json
        data = json.loads(request.body or b"{}")
        return {"event_key": data["event_key"], "reference": data["reference"], "status": data["status"],
                "amount": data.get("amount"), "receipt": data.get("receipt", ""), "reason": data.get("reason", ""), "raw": data}

    def verify(self, payment):
        return None

    def refund(self, payment, amount):
        return "FAKE-REFUND"
