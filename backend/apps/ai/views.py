from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.services import has_platform_permission
from apps.common.countries import LANGUAGE_CODES, LANGUAGE_TABLE
from apps.common.exceptions import ApiError
from apps.common.permissions import IsActiveAccount
from apps.products.models import Product, ProductEvidence
from apps.products.services import valid_hakio_id

from . import services as svc
from .models import TranslationBundle


class _Open(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []


class StatusView(_Open):
    @extend_schema(responses=dict)
    def get(self, request):
        on = svc.configured()
        return Response({"configured": on, "evidence_processing": on and settings.AI_ALLOW_EVIDENCE_PROCESSING,
                         "features": {"listing_draft": on, "search": on, "passport_explain": on, "support": on, "case_summary": on, "runtime_translation": on and settings.AI_ALLOW_RUNTIME_TRANSLATION}})


def lang_of(request):
    lang = str(request.data.get("language", "en"))
    return lang if lang in LANGUAGE_CODES else "en"


class ListingDraftView(APIView):
    throttle_scope = "ai_user"
    permission_classes = [IsActiveAccount]

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        from apps.products.views import get_product
        p = get_product(request.user, request.data.get("product_id"), manage=True)
        svc.require_configured()
        return Response(svc.listing_draft(request.user, p))


class SpecSuggestionsView(APIView):
    throttle_scope = "ai_user"
    permission_classes = [IsActiveAccount]

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        from apps.products.views import get_product
        product = get_product(request.user, request.data.get("product_id"), manage=True)
        svc.require_configured()
        return Response(svc.suggest_product_specs(request.user, product))


class AccountSummaryView(APIView):
    permission_classes = [IsActiveAccount]

    @extend_schema(responses=dict)
    def get(self, request):
        return Response(svc.account_summary(request.user))


class SearchParseView(_Open):
    throttle_scope = "ai_public"

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        q = str(request.data.get("query", "")).strip()
        if len(q) < 3:
            raise ApiError("validation_error", "Describe what you're looking for.", 400, {"query": ["Too short."]})
        svc.require_configured()
        return Response({"filters": svc.parse_search(request.user if request.user.is_authenticated else None, q)})


class PassportExplainView(_Open):
    throttle_scope = "ai_public"

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        code = str(request.data.get("hakio_id", "")).upper()
        p = Product.objects.select_related("model__brand").filter(hakio_id=code).first() if valid_hakio_id(code) else None
        if not p:
            raise ApiError("not_found", "No product found for that HAKIO ID.", 404)
        svc.require_configured()
        return Response(svc.passport_explain(None, p, lang_of(request)))


class SupportView(APIView):
    # Keep guest access while allowing configured JWT authentication for signed-in context.
    permission_classes = [AllowAny]
    throttle_scope = "ai_public"

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        q = str(request.data.get("question", "")).strip()
        if len(q) < 5:
            raise ApiError("validation_error", "Ask your question in a sentence.", 400, {"question": ["Too short."]})
        svc.require_configured()
        return Response(svc.support_answer(request.user, q, lang_of(request)))


class StaffCaseSummaryView(APIView):
    throttle_scope = "ai_staff"

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        from apps.trust.models import IdentityConflict, ProductFlag, SecurityReport
        kind = request.data.get("kind")
        perm, model = {"report": ("trust.review_reports", SecurityReport), "conflict": ("trust.resolve_conflicts", IdentityConflict),
                       "flag": ("trust.review_reports", ProductFlag)}.get(kind, (None, None))
        if not perm:
            raise ApiError("validation_error", "kind must be report or conflict.", 400)
        if not has_platform_permission(request.user, perm):
            raise ApiError("forbidden", "You don't have permission to perform this action.", 403)
        obj = model.objects.select_related("product").filter(pk=request.data.get("id")).first()
        if not obj:
            raise ApiError("not_found", "Case not found.", 404)
        svc.require_configured()
        return Response(svc.case_summary(request.user, kind, obj))


class StaffEvidenceCheckView(APIView):
    throttle_scope = "ai_staff"

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        if not has_platform_permission(request.user, "products.verify_identity"):
            raise ApiError("forbidden", "You don't have permission to perform this action.", 403)
        ev = ProductEvidence.objects.select_related("product").filter(pk=request.data.get("evidence_id")).first()
        if not ev:
            raise ApiError("not_found", "Evidence not found.", 404)
        svc.require_configured()
        return Response(svc.evidence_check(request.user, ev))


class LanguagesView(_Open):
    @extend_schema(responses=dict)
    def get(self, request):
        return Response([{"code": c, "name": n, "rtl": rtl} for c, n, rtl in LANGUAGE_TABLE])


class BundleView(_Open):
    """Strings for languages without a hand-written bundle in the app. Generated once with AI, cached, flagged as machine translated."""
    throttle_scope = "public_lookup"

    @extend_schema(responses=dict)
    def get(self, request, lang):
        if lang not in LANGUAGE_CODES or lang == "en":
            raise ApiError("not_found", "Unknown language.", 404)
        b = TranslationBundle.objects.filter(language=lang).first()
        if b:
            missing = [k for k in svc.english_catalog() if k not in b.strings]
            if missing and settings.AI_ALLOW_RUNTIME_TRANSLATION and svc.configured() and cache.add(f"i18n-lock:{lang}", 1, timeout=120):
                try:  # the app gained new text since this bundle was made: translate only the gap
                    b.strings = {**b.strings, **svc.translate_bundle(lang, only=set(missing))}
                    b.source_hash = svc.catalog_hash()
                    b.save()
                except Exception:  # keep serving what we have; English fills the rest
                    pass
                finally:
                    cache.delete(f"i18n-lock:{lang}")
            return Response({"language": lang, "strings": b.strings, "machine_translated": not b.reviewed})
        today = f"i18n-gen:{timezone.localdate()}"
        if not (settings.AI_ALLOW_RUNTIME_TRANSLATION and svc.configured()):
            raise ApiError("translation_unavailable", "This language isn't available yet.", 404)
        if not cache.add(f"i18n-lock:{lang}", 1, timeout=120):
            raise ApiError("translation_in_progress", "This language is being prepared. Try again in a minute.", 503)
        try:
            if cache.get(today, 0) >= 20:
                raise ApiError("translation_unavailable", "This language isn't available yet.", 404)
            strings = svc.translate_bundle(lang)
            cache.set(today, cache.get(today, 0) + 1, 90000)
            b = TranslationBundle.objects.create(language=lang, strings=strings, source_hash=svc.catalog_hash())
        finally:
            cache.delete(f"i18n-lock:{lang}")
        return Response({"language": lang, "strings": b.strings, "machine_translated": True})
