"""Rule-based scam signals (reliable, free, explainable) plus an optional AI second opinion on listing text.
Signals only appear in the moderators' queue; nothing is blocked or punished automatically."""
import json
import re
from decimal import Decimal
from statistics import median

from .client import AIError
from .models import RiskSignal
from . import services as ai

RISKY_PAYMENT = re.compile(r"\b(western union|moneygram|gift ?cards?|itunes card|google play card|bitcoin|btc|usdt|crypto|zelle|cash ?app)\b|"
                           r"\b(pay|send)\b[^.]{0,30}\b(deposit|advance|first|before (you )?(see|collect|meet))\b|\b(courier|shipping agent|delivery agent)\b[^.]{0,40}\bafter payment\b|"
                           r"\b(release|insurance|customs) fee\b|\b(escrow|secure payment) link\b", re.I)
URGENCY = re.compile(r"\b(urgent(ly)?|must sell today|leaving the country|last price|first come first served|quick sale)\b", re.I)
LINKS = re.compile(r"https?://|www\.", re.I)


def _add(listing, kind, detail, score, source="RULE"):
    if RiskSignal.objects.filter(listing=listing, kind=kind, status="OPEN").exists():
        return None
    return RiskSignal.objects.create(listing=listing, kind=kind, detail=detail[:300], score=score, source=source)


def scan_text(listing, text, where):
    out = []
    if RISKY_PAYMENT.search(text):
        out.append(_add(listing, f"risky_payment_{where}", f"Mentions an advance, untraceable or fee-based payment method in the {where}.", 80))
    if LINKS.search(text) and where == "message":
        out.append(_add(listing, "link_in_message", "A message contains an external link.", 40))
    if URGENCY.search(text) and where == "listing":
        out.append(_add(listing, "urgency_language", "Listing uses pressure language ('urgent', 'last price').", 25))
    return [o for o in out if o]


def price_anomaly(listing):
    from apps.marketplace.models import Listing
    peers = list(Listing.objects.filter(product__model=listing.product.model, currency=listing.currency, status__in=["ACTIVE", "SOLD"]).exclude(pk=listing.pk).values_list("price", flat=True))
    if len(peers) < 3:
        return None
    med = Decimal(str(median(peers)))
    if med > 0 and listing.price < med * Decimal("0.4"):
        return _add(listing, "price_far_below_market", f"Priced at {int(listing.price / med * 100)}% of the median ({len(peers)} comparable listings).", 70)


def ai_listing_second_opinion(listing):
    """Optional: only when AI is configured. A failure here must never affect publishing."""
    if not ai.configured():
        return None
    try:
        data = ai.ask_json("listing_risk", None, str(listing.pk),
                           "You review marketplace listings for scam risk. Look only at the text. Flag pressure tactics, requests for advance/untraceable payment, off-platform deals, "
                           "claims that can't be true, or text that doesn't match a used laptop/phone sale. Return {\"risk\": \"low\"|\"medium\"|\"high\", \"reasons\": [str]}.",
                           json.dumps({"title": ai.redact(listing.title, 140), "description": ai.redact(listing.description, 1500), "price": str(listing.price), "currency": listing.currency}),
                           ["risk", "reasons"], max_tokens=300)
    except Exception:
        return None
    if data.get("risk") == "high" and data.get("reasons"):
        return _add(listing, "ai_text_risk", "AI second opinion: " + "; ".join(str(r) for r in data["reasons"][:3]), 60, source="AI")
    return None


def scan_listing(listing):
    try:
        found = scan_text(listing, f"{listing.title}\n{listing.description}", "listing")
        found.append(price_anomaly(listing))
        if not any(found):
            found.append(ai_listing_second_opinion(listing))
        return [f for f in found if f]
    except Exception:  # scanning must never block a seller
        return []


def scan_message(listing, body: str):
    try:
        return scan_text(listing, body, "message")
    except Exception:
        return []
