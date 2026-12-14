from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.services import has_platform_permission
from apps.audit.services import audit
from apps.common.countries import COUNTRY_CODES
from apps.common.exceptions import ApiError
from apps.common.helpers import DecimalMoney, page_params, validated
from apps.common.permissions import IsActiveAccount
from apps.products.models import Condition, Product
from apps.products.services import core as product_core
from apps.products.views import public_statuses

from . import services as svc
from .models import Conversation, Listing, ListingReport, Offer, Order, OrderDispute, Review, SellerProfile

User = get_user_model()


def need_mod(user):
    if not has_platform_permission(user, "marketplace.moderate"):
        raise ApiError("forbidden", "You don't have permission to perform this action.", 403)


# Seller-entered device specifications. Values remain explicitly seller-reported unless
# independently checked by HAKIO; no specification is inferred from the model name.
PHONE_SPEC_FIELDS = {
    "release_year", "year", "operating_system", "os_version", "screen_size", "display_type", "resolution",
    "refresh_rate", "screen_protection", "peak_brightness", "chipset", "cpu_cores", "gpu",
    "ram_gb", "storage_gb", "expandable_storage", "max_storage_gb", "rear_camera", "rear_camera_count",
    "front_camera", "video_recording", "ois", "flash", "battery_mah", "wired_charging_w",
    "wireless_charging", "reverse_wireless_charging", "battery_health", "charging_port", "sim",
    "network", "wifi", "bluetooth", "nfc", "gps", "usb", "dimensions", "weight_g",
    "fingerprint", "face_unlock", "ip_rating", "headphone_jack", "speakers", "warranty",
    "warranty_remaining", "box_included", "charger_included", "accessories", "proof_of_purchase",
    "known_faults", "repairs", "color"
}
LAPTOP_SPEC_FIELDS = {
    "release_year", "year", "laptop_type", "operating_system", "os_version", "processor_brand",
    "processor_family", "processor_model", "processor_generation", "cpu_cores", "cpu_threads",
    "max_clock_ghz", "ram_gb", "ram_type", "ram_speed", "ram_slots", "max_ram_gb",
    "ram_upgradeable", "storage_gb", "storage_type", "storage_slots", "storage_expansion",
    "graphics_type", "gpu_brand", "gpu_model", "vram_gb", "screen_size", "resolution",
    "display_type", "refresh_rate", "touchscreen", "brightness_nits", "screen_finish",
    "battery_wh", "battery_life", "battery_health", "charger_w", "charging_port",
    "usb_a", "usb_c", "thunderbolt", "hdmi", "ethernet", "audio_jack", "card_reader",
    "wifi", "bluetooth", "weight_kg", "dimensions", "keyboard", "webcam", "microphone",
    "speakers", "fingerprint", "face_unlock", "build_material", "warranty",
    "warranty_remaining", "charger_included", "box_included", "accessories",
    "proof_of_purchase", "known_faults", "repairs", "color"
}
SPEC_LABELS = {
    "release_year": "Release year", "year": "Release year", "operating_system": "Operating system", "os_version": "OS version",
    "screen_size": "Screen size", "display_type": "Display technology", "resolution": "Resolution",
    "refresh_rate": "Refresh rate", "screen_protection": "Screen protection", "peak_brightness": "Peak brightness",
    "chipset": "Processor / chipset", "cpu_cores": "CPU cores", "gpu": "GPU", "ram_gb": "RAM (GB)",
    "storage_gb": "Storage (GB)", "expandable_storage": "Expandable storage", "max_storage_gb": "Maximum storage (GB)",
    "rear_camera": "Rear camera", "rear_camera_count": "Rear camera count", "front_camera": "Front camera",
    "video_recording": "Video recording", "ois": "Optical image stabilisation", "flash": "Flash",
    "battery_mah": "Battery capacity (mAh)", "wired_charging_w": "Wired charging (W)",
    "wireless_charging": "Wireless charging", "reverse_wireless_charging": "Reverse wireless charging",
    "battery_health": "Battery health (%)", "charging_port": "Charging port", "sim": "SIM configuration",
    "network": "Mobile network", "wifi": "Wi-Fi", "bluetooth": "Bluetooth", "nfc": "NFC", "gps": "GPS",
    "usb": "USB", "dimensions": "Dimensions", "weight_g": "Weight (g)", "fingerprint": "Fingerprint reader",
    "face_unlock": "Face recognition", "ip_rating": "Water/dust resistance", "headphone_jack": "Headphone jack",
    "speakers": "Speakers", "warranty": "Warranty", "warranty_remaining": "Warranty remaining",
    "box_included": "Original box", "charger_included": "Original charger", "accessories": "Included accessories",
    "proof_of_purchase": "Proof of purchase", "known_faults": "Known faults", "repairs": "Repairs / replaced parts",
    "color": "Colour", "laptop_type": "Laptop type", "processor_brand": "Processor brand",
    "processor_family": "Processor family", "processor_model": "Exact processor model",
    "processor_generation": "Processor generation", "cpu_threads": "CPU threads", "max_clock_ghz": "Max clock speed (GHz)",
    "ram_type": "RAM type", "ram_speed": "RAM speed", "ram_slots": "RAM slots", "max_ram_gb": "Maximum RAM (GB)",
    "ram_upgradeable": "RAM upgradeable", "storage_type": "Storage type", "storage_slots": "Storage slots",
    "storage_expansion": "Storage expansion", "graphics_type": "Graphics type", "gpu_brand": "GPU brand",
    "gpu_model": "GPU model", "vram_gb": "Graphics memory (GB)", "touchscreen": "Touchscreen",
    "brightness_nits": "Brightness (nits)", "screen_finish": "Screen finish", "battery_wh": "Battery capacity (Wh)",
    "battery_life": "Estimated battery life", "charger_w": "Charger wattage (W)", "usb_a": "USB-A ports",
    "usb_c": "USB-C ports", "thunderbolt": "Thunderbolt", "hdmi": "HDMI", "ethernet": "Ethernet",
    "audio_jack": "Audio jack", "card_reader": "Card reader", "weight_kg": "Weight (kg)",
    "keyboard": "Keyboard", "webcam": "Webcam", "microphone": "Microphone", "build_material": "Build material"
}


def specification_sections(category, attributes):
    allowed = PHONE_SPEC_FIELDS if category == "SMARTPHONE" else LAPTOP_SPEC_FIELDS
    groups = (
        ("Core", {"release_year", "year", "color", "operating_system", "os_version", "laptop_type"}),
        ("Performance", {"chipset", "processor_brand", "processor_family", "processor_model", "processor_generation", "cpu_cores", "cpu_threads", "max_clock_ghz", "gpu", "gpu_brand", "gpu_model", "graphics_type", "vram_gb", "ram_gb", "ram_type", "ram_speed", "ram_slots", "max_ram_gb", "ram_upgradeable", "storage_gb", "storage_type", "storage_slots", "storage_expansion", "expandable_storage", "max_storage_gb"}),
        ("Display", {"screen_size", "display_type", "resolution", "refresh_rate", "screen_protection", "peak_brightness", "touchscreen", "brightness_nits", "screen_finish"}),
        ("Camera", {"rear_camera", "rear_camera_count", "front_camera", "video_recording", "ois", "flash"}),
        ("Battery and charging", {"battery_mah", "battery_wh", "battery_life", "battery_health", "wired_charging_w", "wireless_charging", "reverse_wireless_charging", "charger_w", "charging_port"}),
        ("Connectivity and ports", {"sim", "network", "wifi", "bluetooth", "nfc", "gps", "usb", "usb_a", "usb_c", "thunderbolt", "hdmi", "ethernet", "audio_jack", "card_reader"}),
        ("Physical features", {"dimensions", "weight_g", "weight_kg", "fingerprint", "face_unlock", "ip_rating", "headphone_jack", "speakers", "keyboard", "webcam", "microphone", "build_material"}),
        ("Condition and included items", {"warranty", "warranty_remaining", "box_included", "charger_included", "accessories", "proof_of_purchase", "known_faults", "repairs"}),
    )
    result = []
    for name, keys in groups:
        items = [{"key": k, "label": SPEC_LABELS.get(k, k.replace("_", " ").title()), "value": attributes[k]}
                 for k in keys if k in allowed and attributes.get(k) not in ("", None)]
        if items:
            result.append({"name": name, "items": items})
    return result


def clean_specifications(value, category):
    if not isinstance(value, dict):
        raise serializers.ValidationError("Specifications must be an object.")
    allowed = PHONE_SPEC_FIELDS if category == "SMARTPHONE" else LAPTOP_SPEC_FIELDS
    unknown = set(value) - allowed
    if unknown:
        raise serializers.ValidationError({k: "This specification isn't supported for this device category." for k in unknown})
    cleaned = {}
    for key, raw in value.items():
        if raw in (None, ""):
            continue
        if isinstance(raw, (dict, list, bool)):
            raise serializers.ValidationError({key: "Enter a simple text or numeric value."})
        text = str(raw).strip()
        if len(text) > 160:
            raise serializers.ValidationError({key: "Keep this value under 160 characters."})
        cleaned[key] = text
    return cleaned


def listing_dict(l, detail=False, viewer=None):
    p = l.product
    d = {
        "id": str(l.id), "title": l.title, "price": str(l.price), "currency": l.currency, "condition": l.condition, "status": l.status, "country": l.country, "city": l.city,
        "published_at": l.published_at, "category": p.model.category, "brand": p.model.brand.name, "model": p.model.name,
        "hakio_id": p.hakio_id, "statuses": public_statuses(p),  # four separate facts, never one badge
        "photos": [ph.image.url for ph in l.photos.all()],
        "seller": {"username": l.seller.username, "display_name": getattr(getattr(l.seller, "seller_profile", None), "display_name", l.seller.username), "rating": svc.seller_rating(l.seller)},
    }
    if detail or (viewer is not None and viewer.is_authenticated and viewer.pk == l.seller_id):
        d["attributes"] = dict(p.attributes or {})
        d["specification_sections"] = specification_sections(p.model.category, p.attributes or {})
    if detail:
        d["description"] = l.description
    if viewer is not None and viewer.is_authenticated and viewer.pk == l.seller_id:
        d["is_mine"] = True
        d["suspended_reason"] = l.suspended_reason
        d["product_id"] = str(p.id)
        d["payout_phone"] = l.payout_phone
        cur = svc.current_ownership(p)
        d["ownership_verification_required"] = settings.MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP and (not cur or cur.status != "VERIFIED")
    return d


class ListingIn(serializers.Serializer):
    product_id = serializers.UUIDField(required=False)
    title = serializers.CharField(min_length=5, max_length=140)
    description = serializers.CharField(min_length=20, max_length=3000)
    price = DecimalMoney()
    currency = serializers.CharField(min_length=3, max_length=3)
    condition = serializers.ChoiceField(choices=Condition.choices, required=False)
    country = serializers.CharField(max_length=2)
    city = serializers.CharField(required=False, allow_blank=True, max_length=80)
    payout_phone = serializers.CharField(required=False, allow_blank=True, max_length=20)
    attributes = serializers.DictField(required=False)

    def validate_country(self, v):
        v = v.upper()
        if v not in COUNTRY_CODES:
            raise serializers.ValidationError("Choose a country.")
        return v

    def validate_currency(self, v):
        v = v.upper()
        if v not in settings.MARKETPLACE_CURRENCIES:
            raise serializers.ValidationError("Unsupported currency.")
        return v

    def validate_payout_phone(self, v):
        digits = "".join(ch for ch in v if ch.isdigit())
        if not digits:
            if not v.strip():
                return ""
            raise serializers.ValidationError("Enter a Kenyan M-Pesa number, e.g. 0712 345 678.")
        if digits.startswith("0") and len(digits) == 10:
            digits = "254" + digits[1:]
        elif digits.startswith(("7", "1")) and len(digits) == 9:
            digits = "254" + digits
        if not digits.startswith("254") or len(digits) != 12:
            raise serializers.ValidationError("Enter a Kenyan M-Pesa number, e.g. 0712 345 678.")
        return digits


class SellerProfileView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        sp = SellerProfile.objects.filter(user=request.user).first()
        return Response({"exists": bool(sp), "display_name": sp.display_name if sp else "", "bio": sp.bio if sp else "", "rating": svc.seller_rating(request.user)})

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        name = str(request.data.get("display_name", "")).strip()
        if len(name) < 2 or len(name) > 80:
            raise ApiError("validation_error", "Enter a display name (2–80 characters).", 400, {"display_name": ["Enter a display name."]})
        sp = svc.ensure_seller(request.user, name, str(request.data.get("bio", ""))[:500])
        if "display_name" in request.data:
            sp.display_name, sp.bio = name, str(request.data.get("bio", sp.bio))[:500]
            sp.save()
        return Response({"exists": True, "display_name": sp.display_name, "bio": sp.bio}, status=201)


class PublicSellerView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_scope = "public_lookup"

    @extend_schema(responses=dict)
    def get(self, request, username):
        u = User.objects.filter(username__iexact=username, status="ACTIVE").first()
        sp = u and SellerProfile.objects.filter(user=u).first()
        if not sp:
            raise ApiError("not_found", "Seller not found.", 404)
        reviews = Review.objects.filter(reviewee=u, reviewee_role="SELLER").select_related("reviewer")[:20]
        return Response({"username": u.username, "display_name": sp.display_name, "bio": sp.bio, "member_since": u.date_joined.date(), "rating": svc.seller_rating(u),
                         "completed_sales": Order.objects.filter(seller=u, status="COMPLETED").count(),
                         "reviews": [{"rating": r.rating, "comment": r.comment, "by": r.reviewer.username, "at": r.created_at} for r in reviews]})


class EligibilityView(APIView):
    @extend_schema(responses=dict)
    def get(self, request, pk):
        from apps.products.views import get_product
        p = get_product(request.user, pk, manage=True)
        b = svc.listing_blockers(p, request.user)
        return Response({"eligible": not [x for x in b if x != "already_listed"], "reasons": b})


class BrowseView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_scope = "public_lookup"

    @extend_schema(responses=dict)
    def get(self, request):
        qs = Listing.objects.filter(status="ACTIVE").exclude(product__security_status__in=["UNDER_REVIEW", "REPORTED_LOST", "REPORTED_STOLEN", "THEFT_CONFIRMED", "DISPUTED"])
        if settings.MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP:
            qs = qs.filter(product__ownerships__is_current=True, product__ownerships__status="VERIFIED")
        q = request.query_params
        if q.get("category") in ("LAPTOP", "SMARTPHONE"):
            qs = qs.filter(product__model__category=q["category"])
        if q.get("q"):
            qs = qs.filter(Q(title__icontains=q["q"]) | Q(product__model__name__icontains=q["q"]) | Q(product__model__brand__name__icontains=q["q"]))
        if q.get("country"):
            qs = qs.filter(country=q["country"].upper())
        if q.get("condition"):
            qs = qs.filter(condition=q["condition"])
        if q.get("currency"):
            qs = qs.filter(currency=q["currency"].upper())
        try:
            if q.get("min_price"):
                qs = qs.filter(price__gte=Decimal(q["min_price"]))
            if q.get("max_price"):
                qs = qs.filter(price__lte=Decimal(q["max_price"]))
        except Exception:
            raise ApiError("validation_error", "Invalid price filter.", 400)
        if q.get("identity_verified") == "true":
            qs = qs.filter(product__identity_status="VERIFIED")
        order = {"price_asc": "price", "price_desc": "-price"}.get(q.get("sort"), "-published_at")
        total = qs.count()
        off, size = page_params(request)
        rows = qs.select_related("product__model__brand", "seller__seller_profile").prefetch_related("photos").order_by(order)[off:off + size]
        return Response({"total": total, "results": [listing_dict(l) for l in rows]})


class ListingDetailPublicView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "public_lookup"

    @extend_schema(responses=dict)
    def get(self, request, pk):
        l = Listing.objects.select_related("product__model__brand", "seller__seller_profile").prefetch_related("photos").filter(pk=pk).first()
        mine = l and request.user.is_authenticated and l.seller_id == request.user.pk
        if not l or (l.status not in ("ACTIVE", "RESERVED", "SOLD") and not mine) or (l.product.is_blocked and not mine):
            raise ApiError("not_found", "Listing not found.", 404)
        if l.status == "ACTIVE" and settings.MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP:
            cur = svc.current_ownership(l.product)
            if (not cur or cur.status != "VERIFIED") and not mine:
                raise ApiError("not_found", "Listing not found.", 404)
        return Response(listing_dict(l, detail=True, viewer=request.user))


class MyListingsView(APIView):
    parser_classes = [JSONParser]
    throttle_scope = "marketplace_write"

    @extend_schema(responses=dict)
    def get(self, request):
        qs = Listing.objects.filter(seller=request.user).select_related("product__model__brand", "seller__seller_profile").prefetch_related("photos")
        return Response([listing_dict(l, viewer=request.user) for l in qs])

    @extend_schema(request=ListingIn, responses=dict)
    def post(self, request):
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        d = validated(ListingIn, request.data)
        if not d.get("product_id"):
            raise ApiError("validation_error", "Choose the product to sell.", 400, {"product_id": ["Required."]})
        from apps.products.views import get_product
        p = get_product(request.user, d["product_id"], manage=True)
        specs = clean_specifications(d.pop("attributes", {}), p.model.category)
        if specs:
            p.attributes = {**(p.attributes or {}), **specs}
            p.save(update_fields=["attributes", "updated_at"])
        lst = svc.create_listing(request.user, p, d)
        audit(request.user, "listing.created", lst, request)
        return Response(listing_dict(lst, detail=True, viewer=request.user), status=201)


class ListingManageView(APIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    throttle_scope = "marketplace_write"
    permission_classes = [IsActiveAccount]

    def _mine(self, request, pk):
        l = Listing.objects.select_related("product__model__brand", "seller__seller_profile").filter(pk=pk, seller=request.user).first()
        if not l:
            raise ApiError("not_found", "Listing not found.", 404)
        return l

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk, action):
        l = self._mine(request, pk)
        if action == "publish":
            svc.publish_listing(l, request.user)
        elif action == "withdraw":
            if l.status not in ("ACTIVE", "DRAFT", "SUSPENDED"):
                raise ApiError("conflict", "This listing can't be withdrawn now.", 409)
            l.status = "WITHDRAWN"
            l.save(update_fields=["status", "updated_at"])
        elif action == "photos":
            up = request.FILES.get("image")
            if not up:
                raise ApiError("validation_error", "Attach an image.", 400, {"image": ["Required."]})
            svc.add_photo(l, up, l.photos.count())
        else:
            raise ApiError("not_found", "Unknown action.", 404)
        l.refresh_from_db()
        return Response(listing_dict(l, detail=True, viewer=request.user))

    @extend_schema(request=dict, responses=dict)
    def patch(self, request, pk, action=None):
        l = self._mine(request, pk)
        if l.status not in ("DRAFT", "ACTIVE", "WITHDRAWN"):
            raise ApiError("conflict", "This listing can't be edited now.", 409)
        d = validated(ListingIn, {**{"title": l.title, "description": l.description, "price": str(l.price), "currency": l.currency, "country": l.country}, **request.data})
        for f in ("title", "description", "price", "currency", "country", "city"):
            if f in d:
                setattr(l, f, d[f])
        if "attributes" in d:
            specs = clean_specifications(d["attributes"], l.product.model.category)
            merged = dict(l.product.attributes or {})
            for key, value in d["attributes"].items():
                if value in (None, ""):
                    merged.pop(key, None)
            merged.update(specs)
            l.product.attributes = merged
            l.product.save(update_fields=["attributes", "updated_at"])
        l.save()
        return Response(listing_dict(l, detail=True, viewer=request.user))


class OfferView(APIView):
    permission_classes = [IsActiveAccount]
    throttle_scope = "marketplace_write"

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        l = Listing.objects.filter(pk=pk).first()
        if not l:
            raise ApiError("not_found", "Listing not found.", 404)
        try:
            amount = Decimal(str(request.data.get("amount")))
        except Exception:
            raise ApiError("validation_error", "Enter an amount.", 400, {"amount": ["Enter an amount."]})
        o = svc.make_offer(l, request.user, amount, str(request.data.get("message", ""))[:500])
        return Response({"id": str(o.id), "status": o.status}, status=201)


class OffersListView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        role = request.query_params.get("as", "buyer")
        qs = Offer.objects.select_related("listing", "buyer")
        qs = qs.filter(listing__seller=request.user) if role == "seller" else qs.filter(buyer=request.user)
        return Response([{"id": str(o.id), "listing_id": str(o.listing_id), "title": o.listing.title, "amount": str(o.amount), "currency": o.listing.currency,
                          "message": o.message, "status": o.status, "buyer": o.buyer.username, "created_at": o.created_at} for o in qs[:100]])


class OfferRespondView(APIView):
    permission_classes = [IsActiveAccount]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk, action):
        o = Offer.objects.filter(pk=pk).first()
        if not o or action not in ("accept", "decline", "withdraw"):
            raise ApiError("not_found", "Offer not found.", 404)
        if action == "withdraw":
            if o.buyer_id != request.user.pk or o.status != "PENDING":
                raise ApiError("not_found", "Offer not found.", 404)
            o.status = "WITHDRAWN"
            o.save(update_fields=["status"])
            return Response({"status": o.status})
        offer, order = svc.respond_offer(o, request.user, action == "accept")
        return Response({"status": offer.status, "order_id": str(order.id) if order else None})


class BuyNowView(APIView):
    permission_classes = [IsActiveAccount]
    throttle_scope = "marketplace_write"

    @extend_schema(request=None, responses=dict)
    def post(self, request, pk):
        l = Listing.objects.filter(pk=pk).first()
        if not l:
            raise ApiError("not_found", "Listing not found.", 404)
        o = svc.buy_now(l, request.user)
        return Response(order_dict(o, request.user), status=201)


def _latest_payment(o):
    p = o.payments.order_by("-created_at").first()
    return {"status": p.status, "provider": p.provider, "seller_payout_status": p.seller_payout_status,
            "seller_payout_failure_reason": p.seller_payout_failure_reason} if p else None


def order_dict(o, user):
    return {"id": str(o.id), "listing_id": str(o.listing_id), "title": o.listing.title, "hakio_id": o.product.hakio_id, "price": str(o.price), "currency": o.currency,
            "status": o.status, "payment_mode": o.payment_mode, "role": "buyer" if o.buyer_id == user.pk else "seller", "buyer": o.buyer.username, "seller": o.seller.username,
            "cancel_reason": o.cancel_reason, "created_at": o.created_at, "payment_confirmed_at": o.payment_confirmed_at, "handed_over_at": o.handed_over_at,
            "completed_at": o.completed_at, "reviewed": o.reviews.filter(reviewer=user).exists(),
            "payment": _latest_payment(o), "upfront_available": svc.upfront_available(o.currency, o.listing.payout_phone, o.price),
            "serial_hint": [{"kind": i.kind, "masked": "•" * max(len(i.value) - 4, 0) + i.value[-4:]} for i in o.product.identifiers.all()]}


class OrdersView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        qs = Order.objects.filter(Q(buyer=request.user) | Q(seller=request.user)).select_related("listing", "product", "buyer", "seller")
        return Response([order_dict(o, request.user) for o in qs[:100]])


class OrderActionView(APIView):
    permission_classes = [IsActiveAccount]
    throttle_scope = "marketplace_write"

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk, action):
        u = request.user
        if action == "confirm-payment":
            svc.seller_confirm_payment(pk, u)
        elif action == "payment-method":
            svc.set_payment_method(pk, u, str(request.data.get("method", "")))
        elif action == "report-handover":
            svc.seller_report_handover(pk, u)
        elif action == "confirm-receipt":
            svc.buyer_confirm_receipt(pk, u)
        elif action == "cancel":
            o = Order.objects.filter(pk=pk).first()
            if not o:
                raise ApiError("not_found", "Order not found.", 404)
            svc.cancel_order(o, u, "cancelled_by_party")
        elif action == "dispute":
            reason = str(request.data.get("reason", "")).strip()
            if len(reason) < 20:
                raise ApiError("validation_error", "Describe the problem (at least 20 characters).", 400, {"reason": ["Too short."]})
            svc.open_dispute(pk, u, reason)
        elif action == "review":
            svc.leave_review(pk, u, request.data.get("rating", 0), str(request.data.get("comment", ""))[:1000])
        else:
            raise ApiError("not_found", "Unknown action.", 404)
        o = Order.objects.select_related("listing", "product", "buyer", "seller").get(pk=pk)
        return Response(order_dict(o, u))


class ConversationsView(APIView):
    throttle_scope = "message_send"

    def get_throttles(self):
        # Sending is rate-limited tightly; reading must stay generous because the chat polls for new messages.
        self.throttle_scope = "message_send" if self.request.method == "POST" else "message_read"
        return super().get_throttles()

    @extend_schema(responses=dict)
    def get(self, request):
        qs = Conversation.objects.filter(Q(buyer=request.user) | Q(seller=request.user)).select_related("listing", "buyer", "seller")
        out = []
        for c in qs[:100]:
            last = c.messages.last()
            out.append({"id": str(c.id), "listing_id": str(c.listing_id), "title": c.listing.title, "with": c.seller.username if c.buyer_id == request.user.pk else c.buyer.username,
                        "last_message": last.body[:80] if last else "", "last_message_at": c.last_message_at,
                        "unread": c.messages.filter(read_at__isnull=True).exclude(sender=request.user).count()})
        return Response(out)

    @extend_schema(request=dict, responses=dict)
    def post(self, request):
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        l = Listing.objects.filter(pk=request.data.get("listing_id"), status__in=["ACTIVE", "RESERVED"]).first()
        if not l:
            raise ApiError("not_found", "Listing not found.", 404)
        if l.seller_id == request.user.pk:
            raise ApiError("forbidden", "You can't message yourself.", 403)
        c = svc.conversation_for(l, request.user)
        if request.data.get("body"):
            svc.send_message(c, request.user, str(request.data["body"]))
        return Response({"id": str(c.id)}, status=201)


class MessagesView(APIView):
    throttle_scope = "message_send"

    def get_throttles(self):
        # Sending is rate-limited tightly; reading must stay generous because the chat polls for new messages.
        self.throttle_scope = "message_send" if self.request.method == "POST" else "message_read"
        return super().get_throttles()

    def _conv(self, request, pk):
        c = Conversation.objects.select_related("listing").filter(pk=pk).first()
        if not c or request.user.pk not in (c.buyer_id, c.seller_id):
            raise ApiError("not_found", "Conversation not found.", 404)
        return c

    @extend_schema(responses=dict)
    def get(self, request, pk):
        """Whole thread, or only what is new when the client passes ?after=<ISO timestamp> (used for live polling)."""
        from django.utils import timezone
        from django.utils.dateparse import parse_datetime
        c = self._conv(request, pk)
        c.messages.filter(read_at__isnull=True).exclude(sender=request.user).update(read_at=timezone.now())
        qs = c.messages.all()
        after = parse_datetime(request.query_params.get("after", "")) if request.query_params.get("after") else None
        if after is not None:
            qs = qs.filter(created_at__gt=after)
        msgs = list(qs.order_by("-created_at")[:300])[::-1]
        other = c.seller if request.user.pk == c.buyer_id else c.buyer
        # Newest of my messages the other person has opened: lets the UI show "Seen" without resending the whole thread.
        seen = c.messages.filter(sender=request.user, read_at__isnull=False).order_by("-created_at").values_list("created_at", flat=True).first()
        return Response({"title": c.listing.title, "with": other.username, "incremental": after is not None, "seen_until": seen,
                         "messages": [{"id": str(m.id), "mine": m.sender_id == request.user.pk, "body": m.body, "at": m.created_at} for m in msgs]})

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        m = svc.send_message(self._conv(request, pk), request.user, str(request.data.get("body", "")))
        return Response({"id": str(m.id)}, status=201)


class ListingReportView(APIView):
    permission_classes = [IsActiveAccount]
    throttle_scope = "report_create"

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        l = Listing.objects.filter(pk=pk).first()
        reason = str(request.data.get("reason", "")).strip()
        if not l:
            raise ApiError("not_found", "Listing not found.", 404)
        if len(reason) < 10:
            raise ApiError("validation_error", "Tell us what's wrong (at least 10 characters).", 400, {"reason": ["Too short."]})
        if ListingReport.objects.filter(listing=l, reporter=request.user, status="OPEN").exists():
            raise ApiError("conflict", "You've already reported this listing.", 409)
        ListingReport.objects.create(listing=l, reporter=request.user, reason=reason[:500])
        return Response({"detail": "Thanks, a moderator will review this."}, status=201)


class ModerationView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        need_mod(request.user)
        from apps.ai.models import RiskSignal
        return Response({
            "signals": [{"id": str(x.id), "listing_id": str(x.listing_id), "title": x.listing.title, "status": x.listing.status, "kind": x.kind, "detail": x.detail, "score": x.score, "source": x.source}
                        for x in RiskSignal.objects.filter(status="OPEN").select_related("listing")[:100]],
            "reports": [{"id": str(r.id), "listing_id": str(r.listing_id), "title": r.listing.title, "status": r.listing.status, "reason": r.reason, "reporter": r.reporter.username if r.reporter else None}
                        for r in ListingReport.objects.filter(status="OPEN").select_related("listing", "reporter")[:100]],
            "disputes": [{"id": str(d.id), "order_id": str(d.order_id), "title": d.order.listing.title, "reason": d.reason, "opened_by": d.opened_by.username if d.opened_by else None,
                          "buyer": d.order.buyer.username, "seller": d.order.seller.username, "price": str(d.order.price), "currency": d.order.currency}
                         for d in OrderDispute.objects.filter(status="OPEN").select_related("order__listing", "order__buyer", "order__seller", "opened_by")[:100]]})

    @extend_schema(request=dict, responses=dict)
    def post(self, request, kind, pk):
        need_mod(request.user)
        note = str(request.data.get("note", "")).strip()
        if kind == "report":
            r = ListingReport.objects.select_related("listing").filter(pk=pk, status="OPEN").first()
            decision = request.data.get("decision")
            if not r or decision not in ("suspend", "dismiss") or not note:
                raise ApiError("validation_error", "decision (suspend/dismiss) and a note are required.", 400)
            if decision == "suspend":
                r.listing.status, r.listing.suspended_reason = "SUSPENDED", "moderation"
                r.listing.save(update_fields=["status", "suspended_reason", "updated_at"])
                from apps.notifications.services import notify
                notify(r.listing.seller, "marketplace", "Listing suspended by moderators", note[:200], email=True)
            r.status, r.reviewed_by, r.review_note = ("ACTIONED" if decision == "suspend" else "DISMISSED"), request.user, note[:500]
            r.save()
            audit(request.user, f"listing_report.{decision}", r, request)
            return Response({"status": r.status})
        if kind == "signal":
            from apps.ai.models import RiskSignal
            x = RiskSignal.objects.select_related("listing").filter(pk=pk, status="OPEN").first()
            decision = request.data.get("decision")
            if not x or decision not in ("suspend", "dismiss") or not note:
                raise ApiError("validation_error", "decision (suspend/dismiss) and a note are required.", 400)
            if decision == "suspend":
                x.listing.status, x.listing.suspended_reason = "SUSPENDED", "moderation"
                x.listing.save(update_fields=["status", "suspended_reason", "updated_at"])
            x.status, x.reviewed_by, x.review_note = ("ACTIONED" if decision == "suspend" else "DISMISSED"), request.user, note[:300]
            x.save()
            audit(request.user, f"risk_signal.{decision}", x, request)
            return Response({"status": x.status})
        if kind == "dispute":
            d = OrderDispute.objects.select_related("order").filter(pk=pk).first()
            if not d:
                raise ApiError("not_found", "Dispute not found.", 404)
            svc.resolve_dispute(d, request.user, request.data.get("outcome"), note)
            return Response({"status": d.status})
        raise ApiError("not_found", "Unknown item.", 404)
