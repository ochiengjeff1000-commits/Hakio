"""TEST-ONLY AI client. Returns canned JSON per feature and records every prompt so tests can assert what was (not) sent."""
import json

from apps.ai.client import AIError, BaseAI


class FakeAI(BaseAI):
    calls: list = []
    responses: dict = {}
    fail = False

    def is_configured(self):
        return True

    def chat(self, messages, *, json_mode=False, vision=False, max_tokens=800, temperature=0.2):
        type(self).calls.append({"messages": messages, "vision": vision})
        if type(self).fail:
            raise AIError("http_500")
        feature = messages[0]["content"].split("\n")[0].replace("FEATURE:", "")
        r = type(self).responses.get(feature)
        if callable(r):
            r = r(messages)
        if r is None:
            r = DEFAULTS.get(feature, {})
            if callable(r):
                r = r(messages)
        return r if isinstance(r, str) else json.dumps(r)


DEFAULTS = {
    "listing_draft": {"title": "Dell Latitude 5420 laptop", "description": "A genuine, verified Dell Latitude with 16GB RAM. Comes with its original box. Silver colour, good condition."},
    "search_parse": {"q": "dell", "category": "LAPTOP", "country": "ke", "max_price": 80000, "currency": "kes", "condition": "WEIRD", "sort": "price_asc", "evil": "x"},
    "passport_explain": {"headline": "Not yet checked", "points": ["Nobody has examined whether it is genuine."], "before_you_buy": ["Compare the HAKIO ID."]},
    "support": {"answer": "Open My products and choose Register a product.", "answered_from_articles": True},
    "case_summary": {"summary": "A stolen report.", "inconsistencies": ["No police reference"], "questions": ["Where was it taken?"], "draft_note": "Needs police reference."},
    "evidence_check": {"legible": True, "document_type": "receipt", "serial_or_imei_candidates": ["c02xk1abcd12"], "date": "2026-01-02", "seller_name": "Shop", "total_amount": "85000", "currency": "KES"},
    "listing_risk": {"risk": "low", "reasons": []},
    "translate_ui": lambda m: {"translations": {k: f"[xx] {k}" for k in json.loads(m[1]["content"])}},
}
