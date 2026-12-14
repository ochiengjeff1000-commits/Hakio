from django.core.exceptions import ValidationError as DjErr
from django.http import FileResponse
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.parsers import FormParser, MultiPartParser, JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.services import has_platform_permission
from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.common.helpers import validated
from apps.common.permissions import IsActiveAccount
from apps.common.storage import process_upload, random_name
from apps.products.models import Product
from apps.products.services import can_manage_product, valid_hakio_id

from . import services as svc
from .models import Appeal, ConflictEvidence, IdentityConflict, InvestigationCase, ProductFlag, ReportEvidence, SecurityReport


def need(user, perm):
    if not has_platform_permission(user, perm):
        raise ApiError("forbidden", "You don't have permission to perform this action.", 403)


def report_dict(r, staff=False):
    d = {"id": str(r.id), "product_id": str(r.product_id), "hakio_id": r.product.hakio_id, "product": f"{r.product.model.brand.name} {r.product.model.name}", "kind": r.kind,
         "status": r.status, "description": r.description, "incident_date": r.incident_date, "location": r.location, "police_reference": r.police_reference,
         "review_note": r.review_note, "recovery_requested": r.recovery_requested, "created_at": r.created_at,
         "evidence_count": r.evidence.count(), "appeals": [{"id": str(a.id), "status": a.status, "reason": a.reason, "review_note": a.review_note} for a in r.appeals.all()]}
    if staff:
        d["reporter"] = r.reporter.username if r.reporter else None
        d["recovery_note"] = r.recovery_note
    return d


class ReportIn(serializers.Serializer):
    kind = serializers.ChoiceField(choices=SecurityReport.Kind.choices)
    description = serializers.CharField(min_length=20, max_length=2000)
    incident_date = serializers.DateField()
    location = serializers.CharField(required=False, allow_blank=True, max_length=200)
    police_reference = serializers.CharField(required=False, allow_blank=True, max_length=80)

    def validate_incident_date(self, v):
        from django.utils import timezone
        if v > timezone.localdate():
            raise serializers.ValidationError("The incident date can't be in the future.")
        return v


class ProductReportsView(APIView):
    throttle_scope = "report_create"
    permission_classes = [IsActiveAccount]

    @extend_schema(request=ReportIn, responses=dict)
    def post(self, request, pk):
        from apps.products.views import get_product
        p = get_product(request.user, pk, manage=True)
        d = validated(ReportIn, request.data)
        r = svc.submit_report(p, request.user, d["kind"], d["description"], d["incident_date"], d.get("location", ""), d.get("police_reference", ""))
        return Response(report_dict(r), status=201)


class MyReportsView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        qs = SecurityReport.objects.filter(reporter=request.user).select_related("product__model__brand")
        return Response([report_dict(r) for r in qs])


def my_report(user, pk):
    r = SecurityReport.objects.select_related("product__model__brand", "reporter").filter(pk=pk).first()
    if not r or (r.reporter_id != user.pk and not can_manage_product(user, r.product)):
        raise ApiError("not_found", "Report not found.", 404)
    return r


class ReportActionView(APIView):
    permission_classes = [IsActiveAccount]
    parser_classes = [JSONParser]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk, action):
        r = my_report(request.user, pk)
        text = str(request.data.get("note", request.data.get("reason", ""))).strip()
        if action == "recover":
            svc.request_recovery(r, request.user, text)
        elif action == "withdraw":
            svc.withdraw_report(r, request.user)
        elif action == "appeal":
            if len(text) < 10:
                raise ApiError("validation_error", "Explain why you're appealing (at least 10 characters).", 400, {"reason": ["Too short."]})
            svc.file_appeal(r, request.user, text)
        else:
            raise ApiError("not_found", "Unknown action.", 404)
        r.refresh_from_db()
        return Response(report_dict(r))


class ReportEvidenceView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "evidence_upload"

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        r = my_report(request.user, pk)
        up = request.FILES.get("file")
        if not up:
            raise ApiError("validation_error", "Attach a file.", 400, {"file": ["Required."]})
        try:
            content, ctype = process_upload(up, allow_pdf=True)
        except DjErr as e:
            raise ApiError("validation_error", e.messages[0], 400, {"file": e.messages})
        ev = ReportEvidence(report=r, uploaded_by=request.user, content_type=ctype, note=str(request.data.get("note", ""))[:300])
        ev.file.save(random_name("r", ".pdf" if ctype == "application/pdf" else ".jpg").split("/")[1], content, save=False)
        ev.save()
        return Response({"id": str(ev.id)}, status=201)


class ReportEvidenceFileView(APIView):
    @extend_schema(responses=dict)
    def get(self, request, pk, evidence_id):
        r = SecurityReport.objects.filter(pk=pk).first()
        if not r or (r.reporter_id != request.user.pk and not has_platform_permission(request.user, "trust.review_reports")):
            raise ApiError("not_found", "File not found.", 404)
        ev = r.evidence.filter(pk=evidence_id).first()
        if not ev:
            raise ApiError("not_found", "File not found.", 404)
        resp = FileResponse(ev.file.open("rb"), content_type=ev.content_type)
        resp["X-Content-Type-Options"], resp["Cache-Control"], resp["Content-Security-Policy"] = "nosniff", "private, no-store", "default-src 'none'; sandbox"
        return resp


class FlagView(APIView):
    throttle_scope = "report_create"
    permission_classes = [IsActiveAccount]

    @extend_schema(request=dict, responses=dict)
    def post(self, request, hakio_id):
        code = hakio_id.upper()
        p = Product.objects.filter(hakio_id=code).first() if valid_hakio_id(code) else None
        reason = str(request.data.get("reason", "")).strip()
        if not p:
            raise ApiError("not_found", "No product found for that HAKIO ID.", 404)
        if len(reason) < 20:
            raise ApiError("validation_error", "Describe your concern (at least 20 characters).", 400, {"reason": ["Too short."]})
        if ProductFlag.objects.filter(product=p, reporter=request.user, status="OPEN").exists():
            raise ApiError("conflict", "You've already flagged this product; HAKIO is reviewing.", 409)
        ProductFlag.objects.create(product=p, reporter=request.user, reason=reason[:1000])
        audit(request.user, "flag.created", p, request)
        return Response({"detail": "Thanks. HAKIO staff will review your concern. The owner isn't told who raised it."}, status=201)


class MyConflictsView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        return Response([{"id": str(c.id), "hakio_id": c.product.hakio_id, "status": c.status, "resolution": c.resolution, "resolution_note": c.resolution_note,
                          "created_at": c.created_at, "evidence_count": c.evidence.count()}
                         for c in IdentityConflict.objects.filter(claimant=request.user).select_related("product")])


class ConflictEvidenceView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_scope = "evidence_upload"

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        c = IdentityConflict.objects.filter(pk=pk, claimant=request.user, status="OPEN").first()
        if not c:
            raise ApiError("not_found", "Case not found.", 404)
        up = request.FILES.get("file")
        if not up:
            raise ApiError("validation_error", "Attach a file.", 400, {"file": ["Required."]})
        try:
            content, ctype = process_upload(up, allow_pdf=True)
        except DjErr as e:
            raise ApiError("validation_error", e.messages[0], 400, {"file": e.messages})
        ev = ConflictEvidence(conflict=c, uploaded_by=request.user, content_type=ctype, note=str(request.data.get("note", ""))[:300])
        ev.file.save(random_name("c", ".pdf" if ctype == "application/pdf" else ".jpg").split("/")[1], content, save=False)
        ev.save()
        return Response({"id": str(ev.id)}, status=201)


# --------------------------------------------------------------------------- staff
class StaffReportsView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        need(request.user, "trust.review_reports")
        st = request.query_params.get("status") or None
        qs = SecurityReport.objects.select_related("product__model__brand", "reporter").prefetch_related("appeals")
        qs = qs.filter(status=st) if st else qs.filter(status__in=["SUBMITTED", "UNDER_REVIEW"]) | qs.filter(recovery_requested=True)
        return Response([report_dict(r, staff=True) for r in qs[:100]])


class StaffReportReviewView(APIView):
    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        need(request.user, "trust.review_reports")
        r = SecurityReport.objects.select_related("product__model__brand", "reporter").filter(pk=pk).first()
        if not r:
            raise ApiError("not_found", "Report not found.", 404)
        svc.review_report(r, request.user, request.data.get("decision"), str(request.data.get("note", "")))
        r.refresh_from_db()
        return Response(report_dict(r, staff=True))


class StaffAppealsView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        need(request.user, "trust.review_reports")
        return Response([{"id": str(a.id), "report_id": str(a.report_id), "hakio_id": a.report.product.hakio_id, "report_status": a.report.status, "reason": a.reason,
                          "filed_by": a.filed_by.username if a.filed_by else None, "created_at": a.created_at}
                         for a in Appeal.objects.filter(status="OPEN").select_related("report__product", "filed_by")])

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        need(request.user, "trust.review_reports")
        a = Appeal.objects.select_related("report__product", "filed_by").filter(pk=pk).first()
        if not a:
            raise ApiError("not_found", "Appeal not found.", 404)
        d = request.data.get("decision")
        if d not in ("uphold", "overturn"):
            raise ApiError("validation_error", "decision must be uphold or overturn.", 400)
        svc.review_appeal(a, request.user, d == "uphold", str(request.data.get("note", "")))
        return Response({"status": a.status})


class StaffConflictsView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        need(request.user, "trust.resolve_conflicts")
        qs = IdentityConflict.objects.filter(status="OPEN").select_related("product__model__brand", "claimant")
        return Response([{"id": str(c.id), "hakio_id": c.product.hakio_id, "product": f"{c.product.model.brand.name} {c.product.model.name}", "identifier_kind": c.identifier_kind,
                          "claimant": c.claimant.username if c.claimant else None, "claim_note": c.claim_note, "created_at": c.created_at, "evidence_count": c.evidence.count(),
                          "current_owner": svc_owner(c.product)} for c in qs[:100]])

    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        need(request.user, "trust.resolve_conflicts")
        c = IdentityConflict.objects.select_related("product", "claimant").filter(pk=pk).first()
        if not c:
            raise ApiError("not_found", "Case not found.", 404)
        svc.resolve_conflict(c, request.user, request.data.get("resolution"), str(request.data.get("note", "")))
        return Response({"status": c.status, "resolution": c.resolution})


def svc_owner(product):
    from apps.products.services import current_ownership
    cur = current_ownership(product)
    return cur.owner_label if cur else None


class StaffCasesView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        need(request.user, "trust.review_reports")
        flags = ProductFlag.objects.filter(status="OPEN").select_related("product", "reporter")
        cases = InvestigationCase.objects.filter(status="OPEN").select_related("product")
        return Response({"flags": [{"id": str(f.id), "hakio_id": f.product.hakio_id, "reason": f.reason, "reporter": f.reporter.username if f.reporter else None, "created_at": f.created_at} for f in flags[:100]],
                         "cases": [{"id": str(c.id), "hakio_id": c.product.hakio_id, "reason": c.reason, "created_at": c.created_at} for c in cases[:100]]})

    @extend_schema(request=dict, responses=dict)
    def post(self, request, hakio_id):
        need(request.user, "trust.review_reports")
        p = Product.objects.filter(hakio_id=hakio_id.upper()).first()
        reason = str(request.data.get("reason", "")).strip()
        if not p or len(reason) < 5:
            raise ApiError("validation_error", "A valid HAKIO ID and a reason are required.", 400)
        case = svc.open_case(p, request.user, reason)
        ProductFlag.objects.filter(product=p, status="OPEN").update(status="ACTIONED", reviewed_by=request.user, review_note="Investigation opened")
        return Response({"id": str(case.id)}, status=201)


class StaffCaseCloseView(APIView):
    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        need(request.user, "trust.review_reports")
        c = InvestigationCase.objects.select_related("product").filter(pk=pk).first()
        if not c:
            raise ApiError("not_found", "Case not found.", 404)
        svc.close_case(c, request.user, str(request.data.get("outcome", "")))
        return Response({"status": c.status})


class StaffFlagDismissView(APIView):
    @extend_schema(request=dict, responses=dict)
    def post(self, request, pk):
        need(request.user, "trust.review_reports")
        f = ProductFlag.objects.filter(pk=pk, status="OPEN").first()
        if not f:
            raise ApiError("not_found", "Flag not found.", 404)
        f.status, f.reviewed_by, f.review_note = "DISMISSED", request.user, str(request.data.get("note", ""))[:500]
        f.save()
        return Response({"status": f.status})
