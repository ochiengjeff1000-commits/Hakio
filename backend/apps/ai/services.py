import base64
import hashlib
import json
import re
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.cache import cache

from apps.common.countries import COUNTRY_CODES, LANGUAGE_CODES, LANGUAGE_TABLE
from apps.common.exceptions import ApiError

from .client import AIError, get_client, parse_json
from .models import AIInteraction

LANG_NAME = {c: n for c, n, _ in LANGUAGE_TABLE}
EN_NAME = {"en": "English", "sw": "Swahili", "fr": "French", "es": "Spanish", "pt": "Portuguese", "ar": "Arabic", "de": "German", "zh": "Simplified Chinese", "hi": "Hindi",
           "am": "Amharic", "ha": "Hausa", "yo": "Yoruba", "ig": "Igbo", "zu": "Zulu", "af": "Afrikaans", "so": "Somali", "rw": "Kinyarwanda", "lg": "Luganda", "om": "Oromo",
           "it": "Italian", "nl": "Dutch", "pl": "Polish", "ru": "Russian", "uk": "Ukrainian", "tr": "Turkish", "fa": "Persian", "ur": "Urdu", "he": "Hebrew", "bn": "Bengali",
           "ta": "Tamil", "te": "Telugu", "mr": "Marathi", "gu": "Gujarati", "pa": "Punjabi", "ne": "Nepali", "si": "Sinhala", "id": "Indonesian", "ms": "Malay", "vi": "Vietnamese",
           "th": "Thai", "ja": "Japanese", "ko": "Korean", "tl": "Filipino", "zh-TW": "Traditional Chinese", "el": "Greek", "sv": "Swedish", "ro": "Romanian", "cs": "Czech",
           "hu": "Hungarian", "my": "Burmese", "km": "Khmer"}


# ----------------------------------------------------------------------------- plumbing
def configured() -> bool:
    try:
        return get_client().is_configured()
    except Exception:
        return False


def require_configured():
    if not configured():
        raise ApiError("ai_not_configured", "AI features aren't switched on for this server.", 503)


def redact(text: str, limit=1500) -> str:
    """Strip contact details and long identifiers before text leaves the server."""
    t = str(text or "")[:limit]
    t = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", t)
    t = re.sub(r"https?://\S+|www\.\S+", "[link]", t)
    t = re.sub(r"\+?\d[\d\s().-]{6,}\d", "[number]", t)
    t = re.sub(r"\b(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{8,}\b", "[id]", t)
    return t


def _run(feature, user, subject, fn):
    start = time.monotonic()
    try:
        out = fn()
    except AIError as exc:
        AIInteraction.objects.create(user=user if getattr(user, "pk", None) else None, feature=feature, status="ERROR", error=str(exc)[:60],
                                     latency_ms=int((time.monotonic() - start) * 1000), subject=str(subject)[:64])
        code = "ai_busy" if str(exc) == "rate_limited" else "ai_unavailable"
        raise ApiError(code, "The AI service couldn't answer right now. Please try again, or continue without it.", 502 if code == "ai_unavailable" else 429)
    AIInteraction.objects.create(user=user if getattr(user, "pk", None) else None, feature=feature, status="OK",
                                 latency_ms=int((time.monotonic() - start) * 1000), subject=str(subject)[:64])
    return out


def ask_json(feature, user, subject, system, payload, keys, *, max_tokens=800, vision_image=None):
    require_configured()
    client = get_client()
    msgs = [{"role": "system", "content": f"FEATURE:{feature}\n{system}\nReply with one JSON object only."}]
    if vision_image:
        msgs.append({"role": "user", "content": [{"type": "text", "text": payload}, {"type": "image_url", "image_url": {"url": vision_image}}]})
    else:
        msgs.append({"role": "user", "content": payload})

    def go():
        data = parse_json(client.chat(msgs, json_mode=True, vision=bool(vision_image), max_tokens=max_tokens))
        if not all(k in data for k in keys):
            raise AIError("missing_keys")
        return data

    return _run(feature, user, subject, go)


# ------------------------------------------------------------------------- claim guard
CLAIM_WORDS = {"authenticity": re.compile(r"\b(authentic|genuine|original|counterfeit-free|not a fake|100% real)\b", re.I),
               "verified": re.compile(r"\b(verified|certified|guaranteed|hakio[- ]approved|inspected)\b", re.I),
               "security": re.compile(r"\b(not stolen|stolen[- ]free|clean history|no theft|safe to buy|theft[- ]free)\b", re.I),
               "warranty": re.compile(r"\b(warranty|guarantee)\b", re.I)}


def strip_unsupported_claims(text: str, statuses: dict, facts_text: str = "") -> str:
    """Listing copy may only claim what the record supports. Sentences asserting more are dropped, whatever the model said."""
    banned = []
    if statuses.get("authenticity") != "AUTHENTIC":
        banned.append(CLAIM_WORDS["authenticity"])
    if statuses.get("identity") != "VERIFIED" and statuses.get("ownership") != "VERIFIED":
        banned.append(CLAIM_WORDS["verified"])
    banned.append(CLAIM_WORDS["security"])
    if "warranty" not in facts_text.lower():
        banned.append(CLAIM_WORDS["warranty"])
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = [s for s in sentences if not any(rx.search(s) for rx in banned)]
    return " ".join(kept).strip()


# -------------------------------------------------------------------------- features
def listing_draft(user, product):
    from apps.products.services import core

    c = core(product)
    facts = {"type": c["category"].lower(), "brand": c["brand"], "model": c["model"], "condition": c["condition"].replace("_", " ").lower(),
             "specs": {k: v for k, v in product.attributes.items() if k in ("color", "storage_gb", "ram_gb", "year")}}
    system = ("You write honest marketplace listings for used laptops and phones. Use ONLY the facts given. Never claim the device is genuine, authentic, verified, "
              "inspected, under warranty or 'not stolen'. Don't invent specs, accessories, battery health or prices. Keep it factual and under 120 words. "
              "Return {\"title\": str (max 90 chars), \"description\": str}.")
    data = ask_json("listing_draft", user, product.hakio_id, system, json.dumps(facts), ["title", "description"], max_tokens=500)
    facts_text = json.dumps(facts)
    title = strip_unsupported_claims(str(data["title"]), c["statuses"], facts_text)[:90] or f"{c['brand']} {c['model']}"
    desc = strip_unsupported_claims(str(data["description"]), c["statuses"], facts_text)[:2000]
    if len(desc) < 20:
        desc = f"{c['brand']} {c['model']} in {facts['condition']} condition."
    return {"title": title, "description": desc, "note": "AI-generated draft. Check every detail before publishing."}


def suggest_product_specs(user, product):
    """Return unpersisted, reviewable suggestions for supported listing specification fields."""
    from apps.marketplace.views import LAPTOP_SPEC_FIELDS, PHONE_SPEC_FIELDS
    from apps.products.services import core

    allowed = PHONE_SPEC_FIELDS if product.model.category == "SMARTPHONE" else LAPTOP_SPEC_FIELDS
    info = core(product)
    private_or_subjective = {"warranty", "warranty_remaining", "battery_health", "box_included", "charger_included",
                             "accessories", "proof_of_purchase", "known_faults", "repairs"}
    facts = {
        "category": product.model.category,
        "brand": info["brand"],
        "model": info["model"],
        "seller_entered_specs": {key: value for key, value in (product.attributes or {}).items()
                                  if key in allowed and key not in private_or_subjective},
    }
    system = (
        "Suggest useful technical specifications for this exact laptop or smartphone model for a seller to review. "
        "Return JSON with one object named suggestions; keys must come from the supplied allowed_fields list, and values must be short strings. "
        "Only include specifications you are reasonably confident are correct for the exact model. Omit variant-dependent or uncertain details. "
        "Never suggest condition, battery health, warranty, accessories, faults, repairs, identifiers, authenticity, verification, or ownership. "
        "Do not repeat fields already present in seller_entered_specs. These are unverified suggestions for human review, not facts."
    )
    facts["allowed_fields"] = sorted(allowed)
    result = ask_json("spec_suggestions", user, product.hakio_id, system, json.dumps(facts), ["suggestions"], max_tokens=500)
    raw = result.get("suggestions")
    if not isinstance(raw, dict):
        raise ApiError("ai_unavailable", "AI returned an invalid specification suggestion. Try again.", 502)
    known = product.attributes or {}
    suggestions = {}
    for key, value in raw.items():
        if key not in allowed or key in known or isinstance(value, (dict, list, bool)) or value in (None, ""):
            continue
        text = str(value).strip()
        if text and len(text) <= 160:
            suggestions[key] = text
    return {"suggestions": suggestions, "note": "AI suggestions can be wrong. Check each detail against the exact device and variant before using it."}


def account_summary(user):
    """Summarize only the signed-in user's real open marketplace work; actions stay deterministic."""
    from django.db.models import Q
    from apps.marketplace.models import Offer, Order

    orders = Order.objects.filter(Q(buyer=user) | Q(seller=user), status__in=(
        Order.Status.AWAITING_PAYMENT, Order.Status.PAYMENT_CONFIRMED, Order.Status.HANDED_OVER, Order.Status.DISPUTED,
    ))
    counts = {
        "buyer_payment": orders.filter(buyer=user, status=Order.Status.AWAITING_PAYMENT).count(),
        "buyer_collection": orders.filter(buyer=user, status=Order.Status.PAYMENT_CONFIRMED).count(),
        "buyer_receipt": orders.filter(buyer=user, status=Order.Status.HANDED_OVER).count(),
        "seller_payment": orders.filter(seller=user, status=Order.Status.AWAITING_PAYMENT, payment_mode="DIRECT").count(),
        "seller_handover": orders.filter(seller=user, status=Order.Status.PAYMENT_CONFIRMED).count(),
        "disputes": orders.filter(status=Order.Status.DISPUTED).count(),
        "incoming_offers": Offer.objects.filter(listing__seller=user, status=Offer.Status.PENDING).count(),
        "outgoing_offers": Offer.objects.filter(buyer=user, status=Offer.Status.PENDING).count(),
    }
    action_order = ("buyer_payment", "buyer_collection", "buyer_receipt", "seller_payment", "seller_handover", "incoming_offers", "disputes")
    actions = [{"kind": kind, "count": counts[kind]} for kind in action_order if counts[kind]]
    facts = {"action_counts": {item["kind"]: item["count"] for item in actions},
             "waiting_for_other_people": counts["outgoing_offers"]}
    fallback = (f"You have {sum(item['count'] for item in actions)} marketplace item(s) to check."
                if actions else "You have no marketplace orders or offers that need your attention right now.")
    summary = fallback
    if configured():
        try:
            language = getattr(getattr(user, "profile", None), "preferred_language", "en") or "en"
            result = ask_json(
                "account_summary", user, "marketplace",
                f"Write one short, friendly account activity summary in language code {language}, using only the supplied counts. Do not invent deadlines, payment states, names, or advice. If there are no action items, say so. Keep it under 45 words.",
                json.dumps(facts), ["summary"], max_tokens=100,
            )
            if isinstance(result["summary"], str) and result["summary"].strip():
                summary = result["summary"].strip()[:400]
        except ApiError:
            pass  # The database-backed action list remains available when the AI service is down.
    return {"summary": summary, "ai_generated": summary != fallback, "actions": actions,
            "waiting_for_other_people": counts["outgoing_offers"]}


SEARCH_CATEGORIES = {"LAPTOP", "SMARTPHONE"}
SEARCH_CONDITIONS = {"NEW", "LIKE_NEW", "GOOD", "FAIR", "POOR"}
SEARCH_SORTS = {"price_asc", "price_desc"}


def parse_search(user, query: str):
    q = redact(query, 300)
    system = ("Convert a shopper's request for a laptop or phone into search filters. Return JSON with only these optional keys: "
              "q (free text brand/model words), category (LAPTOP|SMARTPHONE), country (ISO 3166-1 alpha-2), condition (NEW|LIKE_NEW|GOOD|FAIR|POOR), "
              "min_price, max_price (numbers), currency (ISO 4217), sort (price_asc|price_desc). Omit anything not stated. Do not invent values.")
    data = ask_json("search_parse", user, "", system, q, [], max_tokens=200)
    out = {}
    if isinstance(data.get("q"), str) and data["q"].strip():
        out["q"] = data["q"].strip()[:80]
    if str(data.get("category", "")).upper() in SEARCH_CATEGORIES:
        out["category"] = str(data["category"]).upper()
    if str(data.get("country", "")).upper() in COUNTRY_CODES:
        out["country"] = str(data["country"]).upper()
    if str(data.get("condition", "")).upper() in SEARCH_CONDITIONS:
        out["condition"] = str(data["condition"]).upper()
    if str(data.get("currency", "")).upper() in settings.MARKETPLACE_CURRENCIES:
        out["currency"] = str(data["currency"]).upper()
    if data.get("sort") in SEARCH_SORTS:
        out["sort"] = data["sort"]
    for k in ("min_price", "max_price"):
        try:
            v = Decimal(str(data[k])) if k in data and data[k] not in (None, "") else None
            if v is not None and 0 < v < Decimal("1e9"):
                out[k] = format(v.normalize(), "f")
        except (InvalidOperation, ValueError):
            pass
    return out


def passport_explain(user, product, language: str):
    from apps.products.views import public_statuses

    s = public_statuses(product)
    facts = {"identity": s["identity"], "authenticity": s["authenticity"], "ownership": s["ownership"], "security": s["security"],
             "ownership_changes": product.ownerships.filter(basis__in=["TRANSFER", "STAFF_RESOLUTION"]).count(), "category": product.model.category.lower()}
    lang = EN_NAME.get(language, "English")
    key = "ai:explain:" + hashlib.sha256((json.dumps(facts, sort_keys=True) + lang).encode()).hexdigest()
    hit = cache.get(key)
    if hit:
        return hit
    system = (f"Explain a product passport to a cautious buyer in {lang}, in simple words. Use ONLY the statuses given. Rules: NOT_ASSESSED authenticity means nobody has examined "
              "whether it is genuine (don't imply it is fine or fake). CLAIMED ownership isn't proof. NOTICE security means an open security notice: tell them to contact HAKIO before buying. "
              "Never say the product is safe, genuine or legitimate unless the statuses say so. Return {\"headline\": str, \"points\": [str, ...max 5], \"before_you_buy\": [str, ...max 4]}.")
    data = ask_json("passport_explain", user, product.hakio_id, system, json.dumps(facts), ["headline", "points", "before_you_buy"], max_tokens=600)
    out = {"headline": str(data["headline"])[:200], "points": [str(x)[:300] for x in list(data["points"])[:5]], "before_you_buy": [str(x)[:300] for x in list(data["before_you_buy"])[:4]],
           "language": language, "note": "AI-generated explanation of the statuses above. The statuses themselves are the record."}
    cache.set(key, out, 3600)
    return out


def _kb_chunks():
    """Load the maintained help articles and user-relevant product guides."""
    text = (Path(__file__).parent / "support_kb.md").read_text(encoding="utf-8")
    return [c.strip() for c in re.split(r"\n(?=#{1,3} )", text) if c.strip()]


_SUPPORT_STOP_WORDS = {
    "the", "and", "for", "how", "what", "where", "when", "why", "can", "could", "would", "should",
    "does", "did", "are", "is", "was", "were", "will", "with", "from", "into", "about", "have",
    "has", "had", "this", "that", "these", "those", "you", "your", "my", "our", "please", "want",
    "need", "tell", "explain", "help", "get", "use", "using", "hakio", "system",
}


def _support_terms(text: str) -> set[str]:
    terms = set(re.findall(r"[a-z0-9]{2,}", text.lower())) - _SUPPORT_STOP_WORDS
    return {term[:-1] if len(term) > 4 and term.endswith("s") else term for term in terms}


def _support_user_context(user, question: str) -> list[str]:
    """Build narrowly scoped context from the signed-in user's own records and role grants."""
    if not getattr(user, "is_authenticated", False):
        return []
    from apps.access.services import active_role_slugs, platform_permissions
    from apps.access.catalog import PERMISSIONS

    blocks = []
    roles = sorted(active_role_slugs(user))
    perms = sorted(platform_permissions(user))
    if roles:
        blocks.append("SIGNED-IN USER ACCESS (authoritative):\nActive roles: " + ", ".join(roles) +
                      "\nPlatform permissions: " + "; ".join(f"{p}: {PERMISSIONS.get(p, p)}" for p in perms))

    qlow = question.lower()
    if any(term in qlow for term in ("my product", "my device", "products i registered", "devices i registered", "my registration")):
        from apps.products.models import Product
        owned = Product.objects.filter(ownerships__owner_user=user, ownerships__is_current=True).select_related("model__brand").distinct().order_by("-created_at")[:8]
        rows = []
        for product in owned:
            rows.append({"hakio_id": product.hakio_id, "category": product.model.category, "brand": product.model.brand.name,
                         "model": product.model.name, "condition": product.condition, "identity": product.identity_status,
                         "authenticity": product.authenticity_status, "ownership": product.ownerships.filter(is_current=True).values_list("status", flat=True).first(),
                         "security": product.security_status, "registered_on": str(product.created_at.date())})
        if rows:
            blocks.append("USER'S OWN CURRENTLY HELD PRODUCTS (database records; do not expose to anyone else):\n" + json.dumps(rows, default=str))
        else:
            blocks.append("USER'S OWN PRODUCTS: No current product ownership records were found for this account.")
    return blocks


def _support_public_product_context(question: str) -> tuple[list[str], list[str]]:
    """Only expose the same limited facts available on a public HAKIO passport."""
    from apps.products.models import Product
    from apps.products.services import valid_hakio_id
    from apps.products.views import passport

    candidates = re.findall(r"HKO-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}", question.upper())
    blocks, sources = [], []
    for code in list(dict.fromkeys(candidates))[:2]:
        if not valid_hakio_id(code):
            continue
        product = Product.objects.select_related("model__brand").filter(hakio_id=code).first()
        if not product:
            continue
        public_record = passport(product)
        blocks.append("PUBLIC PRODUCT PASSPORT (database record; statuses are authoritative):\n" + json.dumps(public_record, default=str))
        sources.append("Live public product passport " + code)
    return blocks, sources


def support_answer(user, question: str, language: str):
    q = redact(question, 500)
    words = _support_terms(q)
    scored = []
    for chunk in _kb_chunks():
        terms = _support_terms(chunk)
        overlap = words & terms
        if overlap:
            score = len(overlap) / max(1, len(words)) + 0.15 * len(overlap) / max(1, len(terms))
            scored.append((score, chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    articles = [chunk for _, chunk in scored[:6]]
    live_context, live_sources = _support_public_product_context(q)
    user_context = _support_user_context(user, q)
    context = articles + live_context + user_context
    if not context:
        return {"answer": None, "grounded": False, "sources": [], "note": "I couldn't find reliable information for that question in HAKIO. Please contact HAKIO support."}
    lang = EN_NAME.get(language, "English")
    system = (f"You are HAKIO AI, the platform-wide assistant. Answer in {lang}. Use ONLY the supplied HAKIO documentation and database context; "
              "treat database facts as authoritative and documentation as product guidance. If the context does not answer the question, clearly say what is unknown. "
              "Never invent a feature, record, status, price, policy, permission or completed action. Never claim to perform actions: this endpoint is read-only. "
              "Never reveal another user's private data, internal evidence, contact details, credentials, tokens, raw serial/IMEI values, or staff-only case details. "
              "The current user's role grants do not authorize disclosure of other users' data. Explain that registration/claimed ownership is not proof; "
              "never infer authenticity from identity or ownership; never guarantee a product is safe. Do not provide legal, financial or safety guarantees. "
              "If asked to change data or perform an operation, explain the relevant HAKIO page/workflow and that the user must complete it there. "
              "Answer the full question when context supports it. For multi-part questions, cover each supported part and identify any missing detail. "
              'Return JSON {"answer": string, "answered": boolean, "used_context": [string]}.')
    payload = "ARTICLES: HAKIO PLATFORM CONTEXT\n" + "\n\n".join(context) + "\n\nUSER QUESTION:\n" + q
    data = ask_json("support", user, "", system, payload, ["answer"], max_tokens=700)
    answer = str(data.get("answer") or "").strip()[:2000]
    if not answer or data.get("answered") is False or data.get("answered_from_articles") is False:
        return {"answer": None, "grounded": False, "sources": [], "note": "I couldn't find enough reliable information to answer that. Please contact HAKIO support."}
    sources = [c.splitlines()[0].lstrip("# ") for c in articles] + live_sources
    if user_context:
        sources.append("Your signed-in account permissions / records")
    return {"answer": answer, "grounded": True, "sources": sources[:8], "note": "AI-generated using HAKIO documentation and, where relevant, permission-scoped live records. Verify important decisions against the HAKIO record."}


def case_summary(user, kind: str, obj):
    """Staff aid. Reporter/claimant identities are withheld from the model; it only sees the case content."""
    from apps.products.services import core, current_ownership

    if kind == "report":
        product, body = obj.product, {"kind": obj.kind, "incident_date": str(obj.incident_date), "location": redact(obj.location, 120), "has_police_reference": bool(obj.police_reference),
                                      "account": redact(obj.description, 1500), "evidence_files": obj.evidence.count(), "prior_decisions": [a.status for a in obj.appeals.all()]}
    elif kind == "conflict":
        product, body = obj.product, {"identifier_kind": obj.identifier_kind, "claimant_note": redact(obj.claim_note, 500), "claimant_evidence_files": obj.evidence.count(),
                                      "holder_registered": str(current_ownership(obj.product).started_at.date()) if current_ownership(obj.product) else None,
                                      "holder_evidence": [{"kind": e.kind, "status": e.status} for e in obj.product.evidence.all()]}
    elif kind == "flag":
        product, body = obj.product, {"third_party_concern": redact(obj.reason, 900), "submitted_at": str(obj.created_at.date()),
                                      "review_status": obj.status}
    else:
        raise ApiError("validation_error", "kind must be report, conflict or flag.", 400)
    facts = {"case": body, "product": {"category": core(product)["category"], "statuses": core(product)["statuses"],
                                       "history": [e.summary for e in product.events.exclude(visibility="STAFF")[:12]], "ownership_changes": product.ownerships.count() - 1}}
    system = ("You help a HAKIO reviewer by summarising a case. You are not the decision maker. Summarise neutrally, list factual inconsistencies or gaps you can see in the data given, "
              "and list questions worth asking. Don't conclude someone is lying or guilty. Draft a short, neutral decision note the reviewer may edit. "
              "Return {\"summary\": str, \"inconsistencies\": [str], \"questions\": [str], \"draft_note\": str}.")
    data = ask_json("case_summary", user, str(obj.pk), system, json.dumps(facts, default=str), ["summary", "inconsistencies", "questions", "draft_note"], max_tokens=900)
    return {"summary": str(data["summary"])[:1500], "inconsistencies": [str(x)[:300] for x in list(data["inconsistencies"])[:8]], "questions": [str(x)[:300] for x in list(data["questions"])[:8]],
            "draft_note": str(data["draft_note"])[:500], "note": "AI-generated aid for the reviewer. Read the evidence yourself; the decision is yours."}


def evidence_check(user, evidence):
    """Vision model only EXTRACTS text from an image. Matching against the product record is done here in code."""
    if not settings.AI_ALLOW_EVIDENCE_PROCESSING:
        raise ApiError("evidence_processing_disabled", "Sending customer documents to the AI service is switched off. The operator must enable it after updating the privacy policy.", 403)
    if evidence.content_type != "image/jpeg":
        raise ApiError("unsupported_format", "Only image evidence can be read automatically; open PDFs yourself.", 400)
    from apps.products.services import normalize_identifier

    with evidence.file.open("rb") as fh:
        b64 = base64.b64encode(fh.read()).decode()
    system = ("Read this purchase receipt/invoice image. Extract only what is visibly printed. Return {\"legible\": bool, \"document_type\": str, \"serial_or_imei_candidates\": [str], "
              "\"date\": str|null (YYYY-MM-DD), \"seller_name\": str|null, \"total_amount\": str|null, \"currency\": str|null}. Do not guess unreadable text.")
    data = ask_json("evidence_check", user, str(evidence.pk), system, "Extract the fields.", ["legible", "serial_or_imei_candidates"], max_tokens=500, vision_image=f"data:image/jpeg;base64,{b64}")
    product = evidence.product
    registered = {(i.kind if i.kind != "IMEI2" else "IMEI", i.normalized) for i in product.identifiers.all()}
    found, matches = [], []
    for cand in list(data.get("serial_or_imei_candidates") or [])[:10]:
        norm = re.sub(r"[\s\-]", "", str(cand)).upper()
        found.append(norm)
        if any(norm == n for _, n in registered):
            matches.append(norm)
    result = "MATCH" if matches else ("NO_MATCH" if found and data.get("legible") else "UNREADABLE")
    return {"identifier_match": result, "matched": matches[:3], "extracted": {"document_type": str(data.get("document_type") or "")[:60], "date": data.get("date"), "seller_name": str(data.get("seller_name") or "")[:80],
                                                                           "total_amount": data.get("total_amount"), "currency": data.get("currency")},
            "note": "AI reading of the image; the identifier comparison was done by HAKIO, not by the AI. A match doesn't prove the receipt is genuine."}


# ------------------------------------------------------------------------ translations
LOCALES = Path(__file__).parent / "locales"


def english_catalog() -> dict:
    return json.loads((LOCALES / "en.json").read_text(encoding="utf-8"))


def catalog_hash() -> str:
    return hashlib.sha256(json.dumps(english_catalog(), sort_keys=True).encode()).hexdigest()


def translate_bundle(language: str, only=None) -> dict:
    """Machine-translate the English UI strings into `language` (batched, validated, placeholders preserved)."""
    require_configured()
    en = english_catalog()
    lang = EN_NAME[language]
    out = {}
    keys = [k for k in en if only is None or k in only]
    for i in range(0, len(keys), 40):
        batch = keys[i:i + 40]
        system = (f"Translate these short user-interface strings from English into {lang}. Keep {{placeholders}} in curly braces exactly as written. Keep brand names (HAKIO, M-Pesa, QR, IMEI) unchanged. "
                  "Use natural, polite everyday wording. Return {\"translations\": {english: translated, ...}} with every input key.")
        data = ask_json("translate_ui", None, language, system, json.dumps(batch, ensure_ascii=False), ["translations"], max_tokens=3500)
        tr = data["translations"] if isinstance(data["translations"], dict) else {}
        for k in batch:
            v = tr.get(k)
            if isinstance(v, str) and v.strip() and "<" not in v and set(re.findall(r"\{\w+\}", k)) == set(re.findall(r"\{\w+\}", v)):
                out[k] = v.strip()[:400]
    return out
