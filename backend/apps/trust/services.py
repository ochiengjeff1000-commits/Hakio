from django.db import transaction
from django.utils import timezone

from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.lifecycle import services as life
from apps.lifecycle.models import EventKind, LifecycleEvent
from apps.notifications.services import notify
from apps.products.models import OwnershipRecord, SecurityStatus, SecurityStatusEvent
from apps.products.models import BLOCKING_STATUSES

from .models import Appeal, IdentityConflict, InvestigationCase, SecurityReport

S = SecurityStatus
PUBLIC_NOTE = {
    S.CLEAR: "Security status is clear.",
    S.RECOVERED: "A previously reported product has been recovered.",
    S.THEFT_CONFIRMED: "HAKIO has confirmed this product was stolen.",
}


def compute_status(product) -> str:
    reports = list(product.reports.exclude(status__in=["REJECTED", "WITHDRAWN"]))
    if any(r.kind == "STOLEN" and r.status == "CONFIRMED" for r in reports):
        return S.THEFT_CONFIRMED
    if any(r.kind == "STOLEN" and r.status in ("SUBMITTED", "UNDER_REVIEW") for r in reports):
        return S.REPORTED_STOLEN
    if any(r.kind == "LOST" and r.status in ("SUBMITTED", "UNDER_REVIEW", "CONFIRMED") for r in reports):
        return S.REPORTED_LOST
    if product.conflicts.filter(status="OPEN").exists():
        return S.DISPUTED
    if product.cases.filter(status="OPEN").exists():
        return S.UNDER_REVIEW
    if any(r.status == "RECOVERED" for r in reports):
        return S.RECOVERED
    return S.CLEAR


@transaction.atomic
def recompute_security_status(product, actor=None, reason="") -> str:
    """Security status is derived from open reports, conflicts and cases, never edited by hand, so a case
    closing can't leave a stale flag and nothing can be cleared while an allegation is still open."""
    from apps.marketplace.services import on_security_changed

    new = compute_status(product)
    old = product.security_status
    if new == old:
        return new
    product.security_status = new
    product.save(update_fields=["security_status", "updated_at"])
    SecurityStatusEvent.objects.create(product=product, from_status=old, to_status=new, reason=reason[:200], actor=actor if getattr(actor, "pk", None) else None)
    life.record(product, EventKind.SECURITY_STATUS_CHANGED, f"Security status: {S(new).label}", actor=actor,
                visibility=LifecycleEvent.Visibility.PUBLIC if new in (S.THEFT_CONFIRMED, S.CLEAR, S.RECOVERED) else LifecycleEvent.Visibility.OWNER,
                details={"from": old, "to": new})
    if new in BLOCKING_STATUSES:
        on_security_changed(product, f"security_status_{new.lower()}")
    return new


def _owner_users(product):
    cur = product.ownerships.filter(is_current=True).first()
    if not cur:
        return []
    if cur.owner_user:
        return [cur.owner_user]
    from apps.organizations.models import OrganizationMember
    return [m.user for m in OrganizationMember.objects.filter(organization=cur.owner_org, status="ACTIVE", role__slug__in=["owner", "admin"]).select_related("user")]


def open_identity_conflict(product, claimant, kind, note="") -> IdentityConflict:
    conflict = IdentityConflict.objects.filter(product=product, claimant=claimant, status="OPEN").first()
    if not conflict:
        conflict = IdentityConflict.objects.create(product=product, claimant=claimant, identifier_kind=kind, claim_note=note[:500])
        for owner in _owner_users(product):
            notify(owner, "security", "Another registration used your product's identifier",
                   f"Someone tried to register the {kind.lower()} of {product.hakio_id}. HAKIO opened a review. You may be asked for proof of ownership.", email=True)
        audit(claimant, "conflict.opened", conflict, None, product=product.hakio_id)
    recompute_security_status(product, claimant, "Identity conflict opened")
    return conflict


@transaction.atomic
def resolve_conflict(conflict, staff, resolution, note):
    if conflict.status != "OPEN":
        raise ApiError("conflict", "This case is already resolved.", 409)
    if resolution not in IdentityConflict.Resolution.values:
        raise ApiError("validation_error", "Unknown resolution.", 400)
    if not note.strip():
        raise ApiError("validation_error", "A written reason is required.", 400, {"note": ["Required."]})
    product = conflict.product
    if conflict.claimant_id == staff.pk:
        raise ApiError("forbidden", "You can't resolve your own claim.", 403)
    if resolution == "OWNERSHIP_TRANSFERRED" and conflict.claimant:
        from apps.marketplace.services import on_ownership_changed
        from apps.products.services import current_ownership, owner_label
        cur = current_ownership(product)
        if cur:
            cur.is_current, cur.status, cur.ended_at = False, OwnershipRecord.Status.ENDED, timezone.now()
            cur.save(update_fields=["is_current", "status", "ended_at"])
        OwnershipRecord.objects.create(product=product, owner_user=conflict.claimant, owner_label=owner_label(conflict.claimant),
                                       basis=OwnershipRecord.Basis.STAFF_RESOLUTION)
        life.record(product, EventKind.OWNERSHIP_TRANSFERRED, "Ownership reassigned after HAKIO review", source=LifecycleEvent.Source.STAFF, actor=staff,
                    details={"via": "conflict_resolution"})
        on_ownership_changed(product)
    conflict.status, conflict.resolution, conflict.resolved_by = "RESOLVED", resolution, staff
    conflict.resolution_note, conflict.resolved_at = note[:500], timezone.now()
    conflict.save()
    audit(staff, "conflict.resolved", conflict, None, resolution=resolution, product=product.hakio_id)
    recompute_security_status(product, staff, "Identity conflict resolved")
    if conflict.claimant:
        notify(conflict.claimant, "security", "Your registration claim was reviewed", f"Outcome: {conflict.get_resolution_display()}.", email=True)
    return conflict


@transaction.atomic
def submit_report(product, reporter, kind, description, incident_date, location="", police_reference="") -> SecurityReport:
    from apps.products.services import can_manage_product
    if not can_manage_product(reporter, product):
        raise ApiError("forbidden", "Only the current owner can report this product lost or stolen.", 403)
    if SecurityReport.objects.filter(product=product, reporter=reporter, status__in=["SUBMITTED", "UNDER_REVIEW"]).exists():
        raise ApiError("conflict", "You already have an open report for this product.", 409)
    r = SecurityReport.objects.create(product=product, reporter=reporter, kind=kind, description=description, incident_date=incident_date,
                                      location=location, police_reference=police_reference)
    audit(reporter, "report.submitted", r, None, product=product.hakio_id, kind=kind)
    recompute_security_status(product, reporter, f"{kind.title()} report submitted")
    return r


@transaction.atomic
def review_report(report, staff, decision, note):
    if report.status not in ("SUBMITTED", "UNDER_REVIEW") and not (decision == "approve_recovery" and report.recovery_requested):
        raise ApiError("conflict", "This report isn't awaiting review.", 409)
    if report.reporter_id == staff.pk:
        raise ApiError("forbidden", "You can't review your own report.", 403)
    if decision != "start" and not note.strip():
        raise ApiError("validation_error", "A written reason is required.", 400, {"note": ["Required."]})
    mapping = {"start": "UNDER_REVIEW", "confirm": "CONFIRMED", "reject": "REJECTED", "approve_recovery": "RECOVERED"}
    if decision not in mapping:
        raise ApiError("validation_error", "decision must be start, confirm, reject or approve_recovery.", 400)
    report.status = mapping[decision]
    report.reviewed_by, report.review_note, report.reviewed_at = staff, note[:500], timezone.now()
    if decision == "approve_recovery":
        report.recovery_requested = False
    report.save()
    audit(staff, f"report.{decision}", report, None, product=report.product.hakio_id)
    recompute_security_status(report.product, staff, f"Report {decision}")
    if report.reporter and decision != "start":
        notify(report.reporter, "security", f"Your {report.kind.lower()} report: {report.get_status_display().lower()}", note[:200], email=True)
    return report


@transaction.atomic
def request_recovery(report, user, note):
    if report.reporter_id != user.pk:
        raise ApiError("not_found", "Report not found.", 404)
    if report.status in ("SUBMITTED", "UNDER_REVIEW"):  # still only an allegation: reporter may close it directly
        report.status, report.recovery_note = "RECOVERED", note[:500]
        report.save()
        audit(user, "report.recovered_by_reporter", report, None)
        recompute_security_status(report.product, user, "Recovered (reporter)")
    elif report.status == "CONFIRMED":  # confirmed by staff: staff must approve
        report.recovery_requested, report.recovery_note = True, note[:500]
        report.save(update_fields=["recovery_requested", "recovery_note", "updated_at"])
        audit(user, "report.recovery_requested", report, None)
    else:
        raise ApiError("conflict", "This report can't be marked recovered.", 409)
    return report


def withdraw_report(report, user):
    if report.reporter_id != user.pk:
        raise ApiError("not_found", "Report not found.", 404)
    if report.status not in ("SUBMITTED", "UNDER_REVIEW"):
        raise ApiError("conflict", "Only unconfirmed reports can be withdrawn.", 409)
    report.status = "WITHDRAWN"
    report.save(update_fields=["status", "updated_at"])
    audit(user, "report.withdrawn", report, None)
    recompute_security_status(report.product, user, "Report withdrawn")
    return report


@transaction.atomic
def file_appeal(report, user, reason):
    from apps.products.services import can_manage_product
    if report.reporter_id != user.pk and not can_manage_product(user, report.product):
        raise ApiError("not_found", "Report not found.", 404)
    if report.status not in ("REJECTED", "CONFIRMED"):
        raise ApiError("conflict", "Only decided reports can be appealed.", 409)
    if Appeal.objects.filter(report=report, filed_by=user, status="OPEN").exists():
        raise ApiError("conflict", "You already have an open appeal.", 409)
    a = Appeal.objects.create(report=report, filed_by=user, reason=reason)
    audit(user, "appeal.filed", a, None)
    return a


@transaction.atomic
def review_appeal(appeal, staff, uphold, note):
    if appeal.status != "OPEN":
        raise ApiError("conflict", "This appeal is closed.", 409)
    if appeal.report.reviewed_by_id == staff.pk or appeal.filed_by_id == staff.pk:
        raise ApiError("forbidden", "A different reviewer must decide an appeal.", 403)  # four-eyes
    if not note.strip():
        raise ApiError("validation_error", "A written reason is required.", 400, {"note": ["Required."]})
    appeal.status = "UPHELD" if uphold else "OVERTURNED"
    appeal.reviewed_by, appeal.review_note, appeal.reviewed_at = staff, note[:500], timezone.now()
    appeal.save()
    report = appeal.report
    if not uphold:  # overturn: a rejected report is reopened; a confirmed one is withdrawn from the record
        report.status = "UNDER_REVIEW" if report.status == "REJECTED" else "REJECTED"
        report.save(update_fields=["status", "updated_at"])
        recompute_security_status(report.product, staff, "Appeal overturned decision")
    audit(staff, "appeal.reviewed", appeal, None, uphold=uphold)
    if appeal.filed_by:
        notify(appeal.filed_by, "security", "Your appeal was decided", appeal.get_status_display(), email=True)
    return appeal


@transaction.atomic
def open_case(product, staff, reason) -> InvestigationCase:
    case = InvestigationCase.objects.create(product=product, opened_by=staff, reason=reason[:500])
    audit(staff, "case.opened", case, None, product=product.hakio_id)
    recompute_security_status(product, staff, "Investigation opened")
    return case


@transaction.atomic
def close_case(case, staff, outcome):
    if case.status != "OPEN":
        raise ApiError("conflict", "Case already closed.", 409)
    if not outcome.strip():
        raise ApiError("validation_error", "An outcome is required.", 400, {"outcome": ["Required."]})
    case.status, case.outcome, case.closed_by, case.closed_at = "CLOSED", outcome[:500], staff, timezone.now()
    case.save()
    audit(staff, "case.closed", case, None)
    recompute_security_status(case.product, staff, "Investigation closed")
    return case
