from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.notifications.services import notify

from .models import EventKind, LifecycleEvent, ORG_EVENT_RULES, OwnershipTransfer

E = LifecycleEvent


def record(product, kind, summary, *, source=E.Source.SYSTEM, visibility=E.Visibility.PUBLIC, actor=None, org=None,
           occurred_at=None, details=None) -> LifecycleEvent:
    return E.objects.create(
        product=product, kind=kind, source=source, visibility=visibility, summary=summary[:300], details=details or {},
        occurred_at=occurred_at or timezone.now(), recorded_by=actor if getattr(actor, "pk", None) else None,
        organization=org, organization_label=org.legal_name if org else "")


def record_org_event(product, org, actor, kind, summary, occurred_at=None, details=None) -> LifecycleEvent:
    """Supply-chain facts may only be asserted by an organization of the right type that HAKIO has verified."""
    allowed = ORG_EVENT_RULES.get(kind)
    if not allowed:
        raise ApiError("validation_error", "This kind of event can't be recorded by an organization.", 400)
    if org.verification_status != "VERIFIED":
        raise ApiError("organization_not_verified", "Only verified organizations can record supply-chain events.", 403)
    if org.org_type not in allowed:
        raise ApiError("organization_type_not_allowed", "Your organization type can't assert this kind of event.", 403)
    if occurred_at and occurred_at > timezone.now() + timedelta(minutes=5):
        raise ApiError("validation_error", "The event date can't be in the future.", 400)
    return record(product, kind, summary, source=E.Source.ORGANIZATION, actor=actor, org=org, occurred_at=occurred_at, details=details)


def eligibility_for_transfer(product) -> str | None:
    """Reason a product can't change hands right now, or None."""
    if product.is_blocked:
        return f"security_status_{product.security_status.lower()}"
    if product.identity_status == "REJECTED":
        return "identity_rejected"
    return None


def _owner_ok(user, product):
    from apps.products.services import can_manage_product
    return can_manage_product(user, product)


@transaction.atomic
def create_transfer(product, from_user, to_user, note="", order=None) -> OwnershipTransfer:
    from apps.products.services import current_ownership

    cur = current_ownership(product)
    if not cur or not _owner_ok(from_user, product):
        raise ApiError("forbidden", "Only the current owner can transfer this product.", 403)
    if settings.MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP and cur.status != "VERIFIED":
        raise ApiError("transfer_blocked", "Ownership evidence must be verified before this product can be transferred.", 409,
                       {"reason": "ownership_not_verified"})
    if to_user.pk == from_user.pk:
        raise ApiError("validation_error", "Choose someone other than yourself.", 400)
    if to_user.status != "ACTIVE":
        raise ApiError("recipient_unavailable", "That account can't receive products right now.", 400)
    reason = eligibility_for_transfer(product)
    if reason:
        raise ApiError("transfer_blocked", "This product can't be transferred while its security status is unresolved.", 409, {"reason": reason})
    try:
        t = OwnershipTransfer.objects.create(
            product=product, from_user=from_user, from_org=cur.owner_org, to_user=to_user, note=note[:300], order=order,
            expires_at=timezone.now() + timedelta(days=settings.TRANSFER_EXPIRY_DAYS))
    except IntegrityError:
        raise ApiError("conflict", "A transfer is already pending for this product.", 409)
    notify(to_user, "transfer", "Product transfer offered", f"{from_user.username} wants to transfer a {product.model} ({product.hakio_id}) to you.")
    audit(from_user, "transfer.created", t, None, product=product.hakio_id)
    return t


def _expire(t):
    if t.status == "PENDING" and t.expires_at <= timezone.now():
        t.status = "EXPIRED"
        t.decided_at = timezone.now()
        t.save(update_fields=["status", "decided_at"])
    return t


def _block(t, reason):
    t.status, t.block_reason, t.decided_at = "BLOCKED", reason, timezone.now()
    t.save(update_fields=["status", "block_reason", "decided_at"])


def accept_transfer(t: OwnershipTransfer, by_user, via_order=False):
    from apps.marketplace.services import on_ownership_changed
    from apps.products.models import OwnershipRecord
    from apps.products.services import current_ownership, owner_label

    blocked = None
    with transaction.atomic():  # a BLOCKED outcome is committed, then the error is raised after the block
        t = OwnershipTransfer.objects.select_for_update().select_related("product").get(pk=t.pk)
        _expire(t)
        product = t.product
        if t.status != "PENDING" or t.to_user_id != by_user.pk:
            blocked = ApiError("not_found", "Transfer not found or no longer pending.", 404)  # raised after commit so EXPIRED persists
        reason = eligibility_for_transfer(product)  # re-check at acceptance: status may have changed since the offer
        cur = current_ownership(product)
        if blocked:
            pass
        elif reason:
            _block(t, reason)
            blocked = ApiError("transfer_blocked", "This product can't be transferred while its security status is unresolved.", 409, {"reason": reason})
        elif not cur or (cur.owner_user_id != t.from_user_id and not (cur.owner_org_id and cur.owner_org_id == t.from_org_id)):
            _block(t, "owner_changed")
            blocked = ApiError("transfer_blocked", "The sender no longer owns this product.", 409)
        elif settings.MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP and cur.status != "VERIFIED":
            _block(t, "ownership_not_verified")
            blocked = ApiError("transfer_blocked", "Ownership evidence must be verified before this product can be transferred.", 409,
                               {"reason": "ownership_not_verified"})
        else:
            cur.is_current, cur.status, cur.ended_at = False, OwnershipRecord.Status.ENDED, timezone.now()
            cur.save(update_fields=["is_current", "status", "ended_at"])
            OwnershipRecord.objects.create(product=product, owner_user=by_user, owner_label=owner_label(by_user), basis=OwnershipRecord.Basis.TRANSFER)
            t.status, t.decided_at = "ACCEPTED", timezone.now()
            t.save(update_fields=["status", "decided_at"])
            record(product, EventKind.OWNERSHIP_TRANSFERRED, "Ownership transferred", visibility=E.Visibility.PUBLIC,
                   details={"via": "marketplace_order" if via_order else "direct_transfer"})
            on_ownership_changed(product)
            if t.from_user:
                notify(t.from_user, "transfer", "Transfer completed", f"{by_user.username} accepted the transfer of {product.hakio_id}.")
            audit(by_user, "transfer.accepted", t, None, product=product.hakio_id)
    if blocked:
        raise blocked
    return t


def decline_or_cancel(t: OwnershipTransfer, user, accept=False):
    _expire(t)
    if t.status != "PENDING":
        raise ApiError("not_found", "Transfer not found or no longer pending.", 404)
    if user.pk == t.to_user_id:
        t.status = "DECLINED"
    elif user.pk == t.from_user_id or _owner_ok(user, t.product):
        t.status = "CANCELLED"
    else:
        raise ApiError("not_found", "Transfer not found.", 404)
    t.decided_at = timezone.now()
    t.save(update_fields=["status", "decided_at"])
    return t


def block_pending_transfers(product, reason):
    n = OwnershipTransfer.objects.filter(product=product, status="PENDING").update(status="BLOCKED", block_reason=reason, decided_at=timezone.now())
    return n
