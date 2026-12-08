from django.core.exceptions import ValidationError as DjErr
from django.http import FileResponse, HttpResponse
from django.utils import timezone
import segno
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from django.conf import settings
from apps.access.services import has_platform_permission
from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.common.helpers import validated
from apps.common.permissions import IsActiveAccount
from apps.common.storage import process_upload, random_name
from apps.lifecycle import services as life
from apps.lifecycle.models import EventKind, LifecycleEvent
from apps.notifications.services import notify

from . import services as svc
from .models import Category, Condition, IdentifierKind, Product, ProductEvidence, ProductIdentifier, OwnershipRecord


class IdentifierIn(serializers.Serializer):
    kind = serializers.ChoiceField(choices=IdentifierKind.choices)
    value = serializers.CharField(max_length=40)


class RegisterIn(serializers.Serializer):
    category = serializers.ChoiceField(choices=Category.choices)
    brand = serializers.CharField(min_length=2, max_length=80)
    model_name = serializers.CharField(min_length=1, max_length=120)
    identifiers = IdentifierIn(many=True, allow_empty=False)
    attributes = serializers.DictField(required=False)
    condition = serializers.ChoiceField(choices=Condition.choices, required=False)
    organization_id = serializers.UUIDField(required=False)
    claim_note = serializers.CharField(required=False, allow_blank=True, max_length=500)
    declare_ownership = serializers.BooleanField()

    def validate_declare_ownership(self, v):
        if not v:
            raise serializers.ValidationError("Confirm that you own this device (or are authorised to register it for your organization).")
        return v

    def validate_attributes(self, a):
        out = {}
        for k, mx in (("color", 30), ("storage_gb", None), ("ram_gb", None), ("year", None)):
            if k in a and a[k] not in ("", None):
                if mx:
                    out[k] = str(a[k])[:mx]
                else:
                    try:
                        out[k] = int(a[k])
                    except (TypeError, ValueError):
                        raise serializers.ValidationError({k: "Enter a number."})
        return out

    def validate(self, attrs):
        kinds = [i["kind"] for i in attrs["identifiers"]]
        if len(set(kinds)) != len(kinds):
            raise serializers.ValidationError({"identifiers": "Each identifier type can only be given once."})
        if attrs["category"] == "SMARTPHONE" and "IMEI" not in kinds:
            raise serializers.ValidationError({"identifiers": "Smartphones need an IMEI."})
        if attrs["category"] == "LAPTOP" and "SERIAL" not in kinds:
            raise serializers.ValidationError({"identifiers": "Laptops need a serial number."})
        errs = []
        for i in attrs["identifiers"]:
            try:
                svc.normalize_identifier(i["kind"], i["value"])
            except DjErr as e:
                errs.append(f"{i['kind']}: {e.messages[0]}")
        if errs:
            raise serializers.ValidationError({"identifiers": errs})
        return attrs


def get_product(user, pk, manage=False):
    p = Product.objects.select_related("model__brand").filter(pk=pk).first()
    ok = p and (svc.can_manage_product(user, p) if manage else svc.can_view_product(user, p))
    if not ok:
        raise ApiError("not_found", "Product not found.", 404)  # don't reveal that it exists
    return p


def evidence_dict(e):
    return {"id": str(e.id), "kind": e.kind, "content_type": e.content_type, "note": e.note, "status": e.status, "review_note": e.review_note, "created_at": e.created_at}


def detail(product, user):
    cur = svc.current_ownership(product)
    d = svc.core(product)
    d.update({
        "identifiers": [{"kind": i.kind, "value": i.value} for i in product.identifiers.all()],
        "ownership": {"label": cur.owner_label, "status": cur.status, "basis": cur.basis, "since": cur.started_at, "is_organization": bool(cur.owner_org_id),
                      "organization_id": str(cur.owner_org_id) if cur.owner_org_id else None} if cur else None,
        "can_manage": svc.can_manage_product(user, product),
        "evidence": [evidence_dict(e) for e in product.evidence.all()],
        "pending_transfer": bool(product.transfers.filter(status="PENDING").exists()),
        "security_history": [{"from": h.from_status, "to": h.to_status, "reason": h.reason, "at": h.created_at} for h in product.security_history.all()[:20]],
    })
    return d


class ProductListCreateView(APIView):
    parser_classes = [JSONParser]
    throttle_scope = "product_register"

    @extend_schema(responses=dict)
    def get(self, request):
        org_ids = svc.user_org_ids(request.user, "org.view")
        ids = OwnershipRecord.objects.filter(is_current=True).filter(owner_user=request.user).values_list("product_id", flat=True) | \
            OwnershipRecord.objects.filter(is_current=True, owner_org_id__in=org_ids).values_list("product_id", flat=True)
        rows = Product.objects.filter(pk__in=ids).select_related("model__brand").order_by("-created_at")
        return Response([{**svc.core(p), "ownership_label": (svc.current_ownership(p) or OwnershipRecord()).owner_label} for p in rows])

    @extend_schema(request=RegisterIn, responses=dict)
    def post(self, request):
        if not IsActiveAccount().has_permission(request, self):
            raise ApiError("forbidden", "Your account status doesn't allow this action.", 403)
        data = validated(RegisterIn, request.data)
        p = svc.register_product(request.user, dict(data, organization_id=str(data["organization_id"]) if data.get("organization_id") else None), request)
        return Response(detail(p, request.user), status=201)


class ProductDetailView(APIView):
    @extend_schema(responses=dict)
    def get(self, request, pk):
        return Response(detail(get_product(request.user, pk), request.user))

    @extend_schema(request=dict, responses=dict)
    def patch(self, request, pk):
        """Condition and descriptive attributes only. Identifiers can't be edited by users."""
        p = get_product(request.user, pk, manage=True)
        if "condition" in request.data:
            c = request.data["condition"]
            if c not in Condition.values:
                raise ApiError("validation_error", "Choose a valid condition.", 400, {"condition": ["Invalid."]})
            if c != p.condition:
                life.record(p, EventKind.CONDITION_CHANGED, f"Condition reported as {Condition(c).label.lower()}", source=LifecycleEvent.Source.OWNER,
                            visibility=LifecycleEvent.Visibility.OWNER, actor=request.user, details={"from": p.condition, "to": c})
                p.condition = c
        if "attributes" in request.data:
            attrs = RegisterIn().validate_attributes(request.data["attributes"])
            p.attributes = {**p.attributes, **attrs}
        p.save()
        return Response(detail(p, request.user))


class EvidenceView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "evidence_upload"

    @extend_schema(responses=dict)
    def get(self, request, pk):
        return Response([evidence_dict(e) for e in get_product(request.user, pk).evidence.all()])

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        p = get_product(request.user, pk, manage=True)
        kind = request.data.get("kind", "OTHER")
        if kind not in ProductEvidence.Kind.values:
            raise ApiError("validation_error", "Choose an evidence type.", 400, {"kind": ["Invalid."]})
        up = request.FILES.get("file")
        if not up:
            raise ApiError("validation_error", "Attach a file.", 400, {"file": ["Required."]})
        try:
            content, ctype = process_upload(up, allow_pdf=kind != "PHOTO")
        except DjErr as e:
            raise ApiError("validation_error", e.messages[0], 400, {"file": e.messages})
        ev = ProductEvidence(product=p, uploaded_by=request.user, kind=kind, content_type=ctype, note=str(request.data.get("note", ""))[:300])
        ev.file.save(random_name("p", ".pdf" if ctype == "application/pdf" else ".jpg").split("/")[1], content, save=False)
        ev.save()
        if p.identity_status == "UNVERIFIED":
            p.identity_status = "PENDING_REVIEW"
            p.save(update_fields=["identity_status", "updated_at"])
        audit(request.user, "evidence.uploaded", ev, request, product=p.hakio_id, kind=kind)
        return Response(evidence_dict(ev), status=201)


class EvidenceFileView(APIView):
    @extend_schema(responses=dict)
    def get(self, request, pk, evidence_id):
        p = get_product(request.user, pk)
        ev = p.evidence.filter(pk=evidence_id).first()
        if not ev:
            raise ApiError("not_found", "File not found.", 404)
        resp = FileResponse(ev.file.open("rb"), content_type=ev.content_type)
        resp["Content-Disposition"] = 'inline; filename="evidence"'
        resp["X-Content-Type-Options"] = "nosniff"
        resp["Cache-Control"] = "private, no-store"
        resp["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return resp


# ---------------------------------------------------------------- public passport
PUBLIC_SECURITY = {
    "CLEAR": ("CLEAR", "No open security notices."),
    "RECOVERED": ("RECOVERED", "This product was reported and has since been recovered."),
    "THEFT_CONFIRMED": ("THEFT_CONFIRMED", "HAKIO has confirmed this product was stolen. Do not buy it."),
}
OPEN_NOTICE = ("NOTICE", "This product has an open security notice that HAKIO is looking into. Contact HAKIO before buying or accepting it.")


def public_security(product):
    return PUBLIC_SECURITY.get(product.security_status, OPEN_NOTICE)


def public_statuses(product):
    c = svc.core(product)["statuses"]
    s, msg = public_security(product)
    return {"identity": c["identity"], "authenticity": c["authenticity"], "ownership": c["ownership"], "security": s, "security_message": msg}


SOURCE_LABEL = {"OWNER": "Reported by owner (unverified)", "ORGANIZATION": "Asserted by verified organization", "STAFF": "Recorded by HAKIO staff", "SYSTEM": "Recorded by HAKIO"}


def passport(product) -> dict:
    events = product.events.filter(visibility="PUBLIC")
    return {
        "hakio_id": product.hakio_id, "category": product.model.category, "brand": product.model.brand.name, "model": product.model.name,
        "attributes": {k: v for k, v in product.attributes.items() if k in ("color", "storage_gb", "ram_gb", "year")},
        "registered_on": product.created_at.date(),
        "identifiers": [{"kind": i.kind, "masked": svc.mask(i.value)} for i in product.identifiers.all()],
        "statuses": public_statuses(product),
        "ownership_changes": product.ownerships.filter(basis__in=["TRANSFER", "STAFF_RESOLUTION"]).count(),
        "timeline": [{"kind": e.kind, "summary": e.summary, "occurred_at": e.occurred_at, "source": SOURCE_LABEL[e.source], "organization": e.organization_label} for e in events],
        "notes": ["Registration alone isn't proof of ownership.", "Matching serial numbers doesn't prove a device is genuine.",
                  "HAKIO has no manufacturer integration: authenticity shows 'Not assessed' unless a HAKIO inspector or partner has examined the device."],
    }


class PassportView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_scope = "public_lookup"

    @extend_schema(responses=dict)
    def get(self, request, hakio_id):
        code = hakio_id.upper()
        p = Product.objects.select_related("model__brand").filter(hakio_id=code).first() if svc.valid_hakio_id(code) else None
        if not p:
            raise ApiError("not_found", "No product found for that HAKIO ID.", 404)
        return Response(passport(p))


class PassportQRView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_scope = "public_lookup"

    @extend_schema(responses=dict)
    def get(self, request, hakio_id):
        code = hakio_id.upper()
        if not svc.valid_hakio_id(code) or not Product.objects.filter(hakio_id=code).exists():
            raise ApiError("not_found", "No product found for that HAKIO ID.", 404)
        qr = segno.make(f"{settings.FRONTEND_URL.rstrip('/')}/p/{code}", error="m")
        import io
        buf = io.BytesIO()
        qr.save(buf, kind="svg", scale=6, border=2, xmldecl=False, svgns=True, dark="#0a2a5e")
        return HttpResponse(buf.getvalue(), content_type="image/svg+xml")


# ------------------------------------------------------------------------- staff
def _need(user, perm):
    if not has_platform_permission(user, perm):
        raise ApiError("forbidden", "You don't have permission to perform this action.", 403)


def _staff_product(user, hakio_id):
    p = Product.objects.select_related("model__brand").filter(hakio_id=hakio_id.upper()).first()
    if not p:
        raise ApiError("not_found", "Product not found.", 404)
    return p


class StaffProductLookupView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        if not any(has_platform_permission(request.user, x) for x in ("products.verify_identity", "products.assess_authenticity", "trust.review_reports", "trust.resolve_conflicts", "marketplace.moderate")):
            raise ApiError("forbidden", "You don't have permission to perform this action.", 403)
        q = request.query_params.get("q", "").strip()
        if len(q) < 4:
            raise ApiError("validation_error", "Enter at least 4 characters.", 400)
        norm = "".join(ch for ch in q if ch.isalnum()).upper()
        p = Product.objects.filter(hakio_id=q.upper()).first() or (Product.objects.filter(identifiers__normalized=norm).first())
        if not p:
            raise ApiError("not_found", "Product not found.", 404)
        audit(request.user, "staff.product_lookup", p, request)
        d = detail(p, request.user)
        d["staff"] = {"open_conflicts": p.conflicts.filter(status="OPEN").count(), "open_reports": p.reports.filter(status__in=["SUBMITTED", "UNDER_REVIEW"]).count(),
                      "open_cases": p.cases.filter(status="OPEN").count()}
        return Response(d)


class StaffIdentityView(APIView):
    @extend_schema(request=dict, responses=dict)
    def post(self, request, hakio_id):
        _need(request.user, "products.verify_identity")
        p = _staff_product(request.user, hakio_id)
        decision, note = request.data.get("decision"), str(request.data.get("note", "")).strip()
        method = str(request.data.get("method", "")).strip()[:60]
        if decision not in ("verify", "reject") or not note or (decision == "verify" and not method):
            raise ApiError("validation_error", "decision (verify/reject), a method for verification and a note are required.", 400)
        if p.registered_by_id == request.user.pk:
            raise ApiError("forbidden", "You can't verify a product you registered.", 403)
        p.identity_status = "VERIFIED" if decision == "verify" else "REJECTED"
        p.identity_verified_by, p.identity_verified_at, p.identity_method = request.user, timezone.now(), method
        p.save()
        life.record(p, EventKind.IDENTITY_VERIFIED, "Product identity verified by HAKIO" if decision == "verify" else "Product identity rejected after review",
                    source=LifecycleEvent.Source.STAFF, actor=request.user, details={"method": method})
        audit(request.user, f"product.identity_{decision}", p, request, note=note)
        return Response({"identity": p.identity_status})


class StaffAuthenticityView(APIView):
    @extend_schema(request=dict, responses=dict)
    def post(self, request, hakio_id):
        _need(request.user, "products.assess_authenticity")
        p = _staff_product(request.user, hakio_id)
        a, method, note = request.data.get("assessment"), request.data.get("method"), str(request.data.get("note", "")).strip()
        if a not in ("AUTHENTIC", "COUNTERFEIT", "INCONCLUSIVE") or method not in ("PHYSICAL_INSPECTION", "PARTNER_ATTESTATION") or not note:
            raise ApiError("validation_error", "assessment, method (PHYSICAL_INSPECTION or PARTNER_ATTESTATION) and a note are required.", 400)
        p.authenticity_status, p.authenticity_method = a, method
        p.authenticity_assessed_by, p.authenticity_assessed_at = request.user, timezone.now()
        p.save()
        life.record(p, EventKind.AUTHENTICITY_ASSESSED, f"Authenticity assessed: {a.lower()} ({method.replace('_', ' ').lower()})", source=LifecycleEvent.Source.STAFF, actor=request.user)
        audit(request.user, "product.authenticity_assessed", p, request, assessment=a, method=method, note=note)
        if a == "COUNTERFEIT":
            from apps.trust.services import open_case
            open_case(p, request.user, "Assessed counterfeit")
        return Response({"authenticity": p.authenticity_status})


class StaffOwnershipVerifyView(APIView):
    @extend_schema(request=dict, responses=dict)
    def post(self, request, hakio_id):
        _need(request.user, "products.verify_identity")
        p = _staff_product(request.user, hakio_id)
        cur = svc.current_ownership(p)
        note = str(request.data.get("note", "")).strip()
        if not cur or not note:
            raise ApiError("validation_error", "A note is required.", 400)
        if not p.evidence.filter(status="ACCEPTED", kind__in=["PURCHASE", "OWNERSHIP"]).exists():
            raise ApiError("evidence_required", "Accept purchase or ownership evidence first.", 409)
        if cur.owner_user_id == request.user.pk:
            raise ApiError("forbidden", "You can't verify your own ownership.", 403)
        cur.status, cur.verified_by = OwnershipRecord.Status.VERIFIED, request.user
        cur.save(update_fields=["status", "verified_by"])
        audit(request.user, "product.ownership_verified", p, request, note=note)
        return Response({"ownership": cur.status})


class StaffEvidenceView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        _need(request.user, "products.verify_identity")
        rows = ProductEvidence.objects.filter(status="SUBMITTED").select_related("product__model__brand")[:100]
        return Response([{**evidence_dict(e), "hakio_id": e.product.hakio_id, "product": f"{e.product.model.brand.name} {e.product.model.name}", "product_id": str(e.product_id)} for e in rows])

    @extend_schema(request=dict, responses=dict)
    def post(self, request, evidence_id):
        _need(request.user, "products.verify_identity")
        ev = ProductEvidence.objects.filter(pk=evidence_id).select_related("product").first()
        decision, note = request.data.get("decision"), str(request.data.get("note", "")).strip()
        if not ev or ev.status != "SUBMITTED":
            raise ApiError("not_found", "No pending evidence found.", 404)
        if decision not in ("accept", "reject") or (decision == "reject" and not note):
            raise ApiError("validation_error", "decision must be accept or reject (a reason is required to reject).", 400)
        if ev.uploaded_by_id == request.user.pk:
            raise ApiError("forbidden", "You can't review evidence you uploaded.", 403)
        ev.status, ev.reviewed_by, ev.review_note = ("ACCEPTED" if decision == "accept" else "REJECTED"), request.user, note[:300]
        ev.save()
        audit(request.user, f"evidence.{decision}", ev, request)
        if ev.uploaded_by:
            notify(ev.uploaded_by, "security", f"Evidence {ev.status.lower()}", note or "Your evidence was accepted.")
        return Response(evidence_dict(ev))
