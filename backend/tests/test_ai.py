import json

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.ai import risk
from apps.ai import services as ai
from apps.ai.models import AIInteraction, RiskSignal, TranslationBundle
from apps.marketplace.models import Listing
from tests.fake_ai import FakeAI

from .conftest import BASE, laptop_payload, reg_product, staff
from .test_marketplace import LISTING, live_listing, make_seller
from .test_products import png

pytestmark = pytest.mark.django_db


def last_prompt():
    return json.dumps(FakeAI.calls[-1]["messages"], default=str)


def test_status_reports_features(client):
    r = client.get(f"{BASE}/ai/status/").json()
    assert r["configured"] is True and r["features"]["listing_draft"] is True


def test_everything_reports_not_configured_when_ai_is_off(user_factory, settings, client):
    settings.AI_CLIENT_CLASS = "apps.ai.client.GroqClient"
    settings.GROQ_API_KEY = ""
    _, _, c = user_factory()
    p = reg_product(c)
    assert client.get(f"{BASE}/ai/status/").json()["configured"] is False
    for url, body in [("ai/listing-draft/", {"product_id": p["id"]}), ("ai/search-parse/", {"query": "dell laptop"}), ("ai/support/", {"question": "how do I register?"}),
                      ("ai/passport-explain/", {"hakio_id": p["hakio_id"]})]:
        r = c.post(f"{BASE}/{url}", body, format="json")
        assert r.status_code == 503 and r.json()["error"]["code"] == "ai_not_configured", url


def test_listing_draft_removes_claims_the_record_cannot_support(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    r = c.post(f"{BASE}/ai/listing-draft/", {"product_id": p["id"]}, format="json")
    assert r.status_code == 200
    body = r.json()
    text = body["title"] + " " + body["description"]
    for banned in ("genuine", "verified", "original box" if False else "genuine"):
        assert banned not in text.lower()
    assert "AI-generated" in body["note"] and body["description"]
    sent = last_prompt()
    assert "Dell" in sent and "C02XK1ABCD12" not in sent and "amina" not in sent.lower()  # facts only: no serial, no personal data


def test_listing_draft_only_for_owner_and_logs_use(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    assert cb.post(f"{BASE}/ai/listing-draft/", {"product_id": p["id"]}, format="json").status_code == 404
    assert ca.post(f"{BASE}/ai/listing-draft/", {"product_id": p["id"]}, format="json").status_code == 200
    log = AIInteraction.objects.get(feature="listing_draft")
    assert log.status == "OK" and log.subject == p["hakio_id"]
    assert not hasattr(log, "prompt") and not hasattr(log, "output")  # content is never stored


def test_ai_failure_is_graceful(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    FakeAI.fail = True
    r = c.post(f"{BASE}/ai/listing-draft/", {"product_id": p["id"]}, format="json")
    assert r.status_code == 502 and r.json()["error"]["code"] == "ai_unavailable"
    assert AIInteraction.objects.get().status == "ERROR"
    FakeAI.fail = False
    FakeAI.responses["listing_draft"] = "this is not json"
    assert c.post(f"{BASE}/ai/listing-draft/", {"product_id": p["id"]}, format="json").status_code == 502
    FakeAI.responses["listing_draft"] = {"title": "only a title"}
    assert c.post(f"{BASE}/ai/listing-draft/", {"product_id": p["id"]}, format="json").status_code == 502  # missing keys


def test_claim_stripper_keeps_honest_sentences():
    out = ai.strip_unsupported_claims("Great laptop. It is 100% genuine. Verified by HAKIO. Not stolen. Has 16GB RAM.", {"authenticity": "NOT_ASSESSED", "identity": "UNVERIFIED", "ownership": "CLAIMED"})
    assert out == "Great laptop. Has 16GB RAM."
    ok = ai.strip_unsupported_claims("Assessed genuine by an inspector.", {"authenticity": "AUTHENTIC", "identity": "UNVERIFIED", "ownership": "CLAIMED"})
    assert "genuine" in ok


def test_search_parse_validates_everything_the_model_returns(client):
    r = client.post(f"{BASE}/ai/search-parse/", {"query": "Dell laptop under 80k in Nairobi"}, format="json")
    assert r.status_code == 200
    f = r.json()["filters"]
    assert f == {"q": "dell", "category": "LAPTOP", "country": "KE", "currency": "KES", "sort": "price_asc", "max_price": "80000"}  # bogus condition and unknown key dropped
    FakeAI.responses["search_parse"] = {"max_price": "-5", "min_price": "abc", "country": "ZZ", "category": "TOASTER", "q": "x" * 500}
    f2 = client.post(f"{BASE}/ai/search-parse/", {"query": "whatever you like"}, format="json").json()["filters"]
    assert "max_price" not in f2 and "min_price" not in f2 and "country" not in f2 and "category" not in f2 and len(f2["q"]) == 80
    assert client.post(f"{BASE}/ai/search-parse/", {"query": "x"}, format="json").status_code == 400


def test_search_query_is_redacted_before_leaving_the_server(client):
    client.post(f"{BASE}/ai/search-parse/", {"query": "laptop, call me on +254 712 345 678 or mail bob@example.com or see https://evil.example/x"}, format="json")
    sent = last_prompt()
    for leak in ("254 712", "bob@example.com", "evil.example"):
        assert leak not in sent
    assert "[number]" in sent and "[email]" in sent and "[link]" in sent


def test_public_ai_endpoints_are_rate_limited(client, monkeypatch):
    from rest_framework.throttling import ScopedRateThrottle
    monkeypatch.setitem(ScopedRateThrottle.THROTTLE_RATES, "ai_public", "3/minute")
    codes = [client.post(f"{BASE}/ai/search-parse/", {"query": "dell laptop"}, format="json").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_passport_explain_uses_only_statuses_and_caches(user_factory, client):
    _, _, c = user_factory()
    p = reg_product(c)
    r = client.post(f"{BASE}/ai/passport-explain/", {"hakio_id": p["hakio_id"], "language": "sw"}, format="json")
    assert r.status_code == 200 and r.json()["language"] == "sw" and "AI-generated" in r.json()["note"]
    sent = last_prompt()
    assert "Swahili" in sent and "C02XK1ABCD12" not in sent and "amina" not in sent.lower() and p["hakio_id"] not in sent
    n = len(FakeAI.calls)
    client.post(f"{BASE}/ai/passport-explain/", {"hakio_id": p["hakio_id"], "language": "sw"}, format="json")
    assert len(FakeAI.calls) == n  # identical statuses+language served from cache
    assert client.post(f"{BASE}/ai/passport-explain/", {"hakio_id": "HKO-0000-0000-0000"}, format="json").status_code == 404


def test_support_answers_only_from_help_articles(client):
    r = client.post(f"{BASE}/ai/support/", {"question": "How do I register a laptop?"}, format="json").json()
    assert r["grounded"] is True and r["sources"] and "AI-generated" in r["note"]
    assert "ARTICLES:" in last_prompt() and "serial" in last_prompt().lower()
    n = len(FakeAI.calls)
    nothing = client.post(f"{BASE}/ai/support/", {"question": "plugh frobnicate quuxbar"}, format="json").json()
    assert nothing["grounded"] is False and nothing["answer"] is None and len(FakeAI.calls) == n  # no matching article: the model isn't even asked
    FakeAI.responses["support"] = {"answer": "I made this up", "answered_from_articles": False}
    assert client.post(f"{BASE}/ai/support/", {"question": "How do I register a laptop?"}, format="json").json()["grounded"] is False


def test_support_uses_live_public_passport_and_only_the_signed_in_users_own_records(user_factory):
    owner, _, owner_client = user_factory("owner@example.com", "owner_one")
    other, _, other_client = user_factory("other@example.com", "other_one")
    p = reg_product(owner_client)

    response = owner_client.post(f"{BASE}/ai/support/", {"question": f"Explain my product {p['hakio_id']}"}, format="json")
    assert response.status_code == 200 and response.json()["grounded"] is True
    prompt = last_prompt()
    assert p["hakio_id"] in prompt
    assert "PUBLIC PRODUCT PASSPORT" in prompt
    assert "USER'S OWN CURRENTLY HELD PRODUCTS" in prompt

    FakeAI.calls.clear()
    other_client.post(f"{BASE}/ai/support/", {"question": "Show my products"}, format="json")
    other_prompt = last_prompt()
    assert p["hakio_id"] not in other_prompt
    assert "No current product ownership records" in other_prompt



def test_case_summary_is_staff_only_and_withholds_identities(two_users, user_factory):
    (ua, _, ca), _ = two_users
    p = reg_product(ca)
    rep = ca.post(f"{BASE}/products/{p['id']}/reports/", dict(kind="STOLEN", description="Taken from my bag. Call me on 0712345678 or email amina@example.com for details.", incident_date="2026-11-01"), format="json").json()
    so, sc = staff(user_factory, "security_officer", "so@example.com", "so_one")
    assert ca.post(f"{BASE}/ai/staff/case-summary/", {"kind": "report", "id": rep["id"]}, format="json").status_code == 403
    r = sc.post(f"{BASE}/ai/staff/case-summary/", {"kind": "report", "id": rep["id"]}, format="json")
    assert r.status_code == 200 and "decision is yours" in r.json()["note"] and r.json()["draft_note"]
    sent = last_prompt()
    assert "0712345678" not in sent and "amina@example.com" not in sent and "amina_o" not in sent and "Amina" not in sent
    vo, vc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    assert vc.post(f"{BASE}/ai/staff/case-summary/", {"kind": "report", "id": rep["id"]}, format="json").status_code == 403  # needs the matching permission
    assert sc.post(f"{BASE}/ai/staff/case-summary/", {"kind": "nope", "id": rep["id"]}, format="json").status_code == 400


def test_evidence_check_extracts_but_matching_is_done_in_code(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    ev = c.post(f"{BASE}/products/{p['id']}/evidence/", {"kind": "PURCHASE", "file": SimpleUploadedFile("r.png", png(), content_type="image/png")}, format="multipart").json()
    vo, vc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    assert c.post(f"{BASE}/ai/staff/evidence-check/", {"evidence_id": ev["id"]}, format="json").status_code == 403
    r = vc.post(f"{BASE}/ai/staff/evidence-check/", {"evidence_id": ev["id"]}, format="json")
    assert r.status_code == 200 and r.json()["identifier_match"] == "MATCH" and r.json()["matched"] == ["C02XK1ABCD12"]
    assert FakeAI.calls[-1]["vision"] is True
    img = [m for m in FakeAI.calls[-1]["messages"] if isinstance(m["content"], list)][0]["content"][1]["image_url"]["url"]
    assert img.startswith("data:image/jpeg;base64,")
    FakeAI.responses["evidence_check"] = {"legible": True, "serial_or_imei_candidates": ["DIFFERENT12345"]}
    assert vc.post(f"{BASE}/ai/staff/evidence-check/", {"evidence_id": ev["id"]}, format="json").json()["identifier_match"] == "NO_MATCH"
    FakeAI.responses["evidence_check"] = {"legible": False, "serial_or_imei_candidates": []}
    assert vc.post(f"{BASE}/ai/staff/evidence-check/", {"evidence_id": ev["id"]}, format="json").json()["identifier_match"] == "UNREADABLE"


def test_evidence_check_is_off_unless_the_operator_allows_it(user_factory, settings):
    settings.AI_ALLOW_EVIDENCE_PROCESSING = False
    _, _, c = user_factory()
    p = reg_product(c)
    ev = c.post(f"{BASE}/products/{p['id']}/evidence/", {"kind": "PURCHASE", "file": SimpleUploadedFile("r.png", png(), content_type="image/png")}, format="multipart").json()
    vc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")[1]
    r = vc.post(f"{BASE}/ai/staff/evidence-check/", {"evidence_id": ev["id"]}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "evidence_processing_disabled" and not FakeAI.calls
    assert client_status(vc)["evidence_processing"] is False


def client_status(c):
    return c.get(f"{BASE}/ai/status/").json()


def test_pdf_evidence_is_not_sent_to_the_vision_model(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    ev = c.post(f"{BASE}/products/{p['id']}/evidence/", {"kind": "PURCHASE", "file": SimpleUploadedFile("r.pdf", b"%PDF-1.4 x", content_type="application/pdf")}, format="multipart").json()
    vc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")[1]
    r = vc.post(f"{BASE}/ai/staff/evidence-check/", {"evidence_id": ev["id"]}, format="json")
    assert r.status_code == 400 and not FakeAI.calls


# --------------------------------------------------------------------------- scam signals
def test_risky_payment_language_in_listing_is_flagged_not_blocked(user_factory):
    _, _, c = user_factory()
    p = reg_product(c)
    make_seller(c)
    l = c.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"], "description": "Selling fast. Send a deposit first via Western Union and a courier will deliver after payment."}, format="json").json()
    pub = c.post(f"{BASE}/marketplace/listings/{l['id']}/publish/")
    assert pub.status_code == 200 and pub.json()["status"] == "ACTIVE"  # signals never block
    sig = RiskSignal.objects.get(kind="risky_payment_listing")
    assert sig.score == 80 and sig.status == "OPEN"
    assert "risk" not in str(pub.json()).lower() and "signal" not in str(pub.json()).lower()  # seller isn't told how the check works


def test_price_far_below_market_needs_peers_and_flags(user_factory):
    users = [user_factory(email=f"u{i}@example.com", username=f"seller_{i}") for i in range(5)]
    for i, (_, _, c) in enumerate(users[:4]):
        live_listing(c, laptop_payload(serial=f"PEERSERIAL{i:03d}"))
    assert not RiskSignal.objects.filter(kind="price_far_below_market").exists()  # fewer than 3 peers earlier: no signal
    _, _, c5 = users[4]
    p = reg_product(c5, laptop_payload(serial="CHEAPSERIAL001"))
    make_seller(c5)
    l = c5.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"], "price": "20000"}, format="json").json()
    c5.post(f"{BASE}/marketplace/listings/{l['id']}/publish/")
    assert RiskSignal.objects.filter(kind="price_far_below_market").exists()


def test_ai_second_opinion_adds_signal_only_when_high_risk(user_factory):
    _, _, c = user_factory()
    FakeAI.responses["listing_risk"] = {"risk": "high", "reasons": ["Asks the buyer to pay a release fee"]}
    live_listing(c)
    assert RiskSignal.objects.get(kind="ai_text_risk").source == "AI"
    sent = [call for call in FakeAI.calls if "listing_risk" in call["messages"][0]["content"]][0]
    assert "amina@example.com" not in json.dumps(sent, default=str)


def test_ai_failure_never_blocks_publishing(user_factory):
    _, _, c = user_factory()
    FakeAI.fail = True
    p, l = live_listing(c)
    assert l["status"] == "ACTIVE" and not RiskSignal.objects.exists()


def test_message_with_advance_payment_warns_recipient_and_flags_listing(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p, l = live_listing(ca)
    cid = cb.post(f"{BASE}/marketplace/conversations/", {"listing_id": l["id"], "body": "Is it available?"}, format="json").json()["id"]
    assert not RiskSignal.objects.exists()
    ca.post(f"{BASE}/marketplace/conversations/{cid}/", {"body": "Yes. Send a deposit first, pay before you see it, via bitcoin."}, format="json")
    assert RiskSignal.objects.filter(kind="risky_payment_message").exists()
    assert any("Be careful" in n["title"] for n in cb.get(f"{BASE}/notifications/").json())


def test_moderators_can_dismiss_or_act_on_signals(two_users, user_factory):
    (_, _, ca), _ = two_users
    p = reg_product(ca)
    make_seller(ca)
    l = ca.post(f"{BASE}/marketplace/listings/", {**LISTING, "product_id": p["id"], "description": "Pay a release fee first via Western Union please and bitcoin ok."}, format="json").json()
    ca.post(f"{BASE}/marketplace/listings/{l['id']}/publish/")
    mod, mc = staff(user_factory, "marketplace_moderator", "mod@example.com", "mod_one")
    sig = mc.get(f"{BASE}/staff/marketplace/").json()["signals"][0]
    assert ca.get(f"{BASE}/staff/marketplace/").status_code == 403
    assert mc.post(f"{BASE}/staff/marketplace/signal/{sig['id']}/", {"decision": "suspend"}, format="json").status_code == 400  # reason required
    assert mc.post(f"{BASE}/staff/marketplace/signal/{sig['id']}/", {"decision": "suspend", "note": "Advance payment demand"}, format="json").status_code == 200
    assert Listing.objects.get().status == "SUSPENDED" and Listing.objects.get().suspended_reason == "moderation"


def test_redaction_helper():
    out = ai.redact("Mail a.b@c.io, call +254 700-111-222, serial C02XK1ABCD12, see www.x.com and http://y.z/1")
    assert "a.b@c.io" not in out and "700-111" not in out and "C02XK1ABCD12" not in out and "www.x.com" not in out and "y.z" not in out


# ------------------------------------------------------------------------------ languages
def test_language_list_covers_many_languages_with_rtl_flags(client):
    langs = client.get(f"{BASE}/i18n/languages/").json()
    codes = {l["code"] for l in langs}
    assert len(langs) >= 45 and {"en", "sw", "ar", "zh", "hi", "yo", "zu", "fa", "ur", "he", "bn", "ja", "ko", "ru"} <= codes
    assert {l["code"] for l in langs if l["rtl"]} == {"ar", "fa", "ur", "he"}


def test_preferred_language_accepts_all_listed_languages(user_factory):
    _, _, c = user_factory()
    assert c.patch(f"{BASE}/account/profile/", {"preferred_language": "zh-TW"}, format="json").status_code == 200
    assert c.patch(f"{BASE}/account/profile/", {"preferred_language": "klingon"}, format="json").status_code == 400


def test_machine_translation_is_generated_once_validated_and_flagged(client):
    r = client.get(f"{BASE}/i18n/yo/")
    assert r.status_code == 200 and r.json()["machine_translated"] is True
    en = json.loads(open(ai.LOCALES / "en.json", encoding="utf-8").read())
    assert set(r.json()["strings"]) == set(en)
    n = len(FakeAI.calls)
    assert client.get(f"{BASE}/i18n/yo/").status_code == 200 and len(FakeAI.calls) == n  # cached, no second AI call
    assert TranslationBundle.objects.get(language="yo").reviewed is False


def test_translation_validation_rejects_broken_output(client):
    def broken(messages):
        keys = json.loads(messages[1]["content"])
        return {"translations": {k: ("<script>x</script>" if i == 0 else (k.replace("{n}", "") if "{n}" in k else f"ok {k}")) for i, k in enumerate(keys)}}
    FakeAI.responses["translate_ui"] = broken
    out = client.get(f"{BASE}/i18n/ig/").json()["strings"]
    assert not any("<" in v for v in out.values())  # HTML dropped
    assert all(("{n}" in v) == ("{n}" in k) for k, v in out.items())  # placeholders must survive


def test_unknown_or_disabled_language_falls_back_cleanly(client, settings):
    assert client.get(f"{BASE}/i18n/xx/").status_code == 404 and client.get(f"{BASE}/i18n/en/").status_code == 404
    settings.AI_ALLOW_RUNTIME_TRANSLATION = False
    r = client.get(f"{BASE}/i18n/zu/")
    assert r.status_code == 404 and r.json()["error"]["code"] == "translation_unavailable"


def test_translate_locales_command(db):
    from django.core.management import call_command
    call_command("translate_locales", "--lang", "so")
    assert TranslationBundle.objects.filter(language="so").exists()


def test_english_catalogue_in_backend_matches_the_frontend():
    import pathlib
    fe = json.loads((pathlib.Path(__file__).resolve().parents[2] / "frontend/src/i18n/en.json").read_text(encoding="utf-8")) if (pathlib.Path(__file__).resolve().parents[2] / "frontend/src/i18n/en.json").exists() else None
    if fe is not None:  # the repo layout in CI/Docker may not include the frontend
        assert fe == ai.english_catalog()


@pytest.mark.parametrize("lang,needle", [("fr", "code de vérification"), ("sw", "msimbo"), ("es", "código"), ("pt", "código"), ("ar", "رمز"), ("hi", "कोड")])
def test_verification_email_follows_the_chosen_language(client, lang, needle):
    from .conftest import individual_payload
    r = client.post(f"{BASE}/auth/register/individual/", individual_payload(preferred_language=lang), format="json")
    assert r.status_code == 202
    m = mail.outbox[-1]
    assert needle in m.subject + m.body
    import re
    assert re.search(r"\d{6}", m.body) and ('dir="rtl"' in m.alternatives[0][0]) == (lang == "ar")


def test_email_defaults_to_english_for_unshipped_languages(client):
    from .conftest import individual_payload
    client.post(f"{BASE}/auth/register/individual/", individual_payload(preferred_language="yo"), format="json")
    assert "is your HAKIO verification code" in mail.outbox[-1].subject
