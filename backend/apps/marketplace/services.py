import io
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from apps.access.models import Role
from apps.access.services import active_role_slugs, grant_role
from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.common.validators import PHOTO_FORMATS
from apps.lifecycle import services as life
from apps.lifecycle.models import EventKind
from apps.notifications.services import notify
from apps.products.models import BLOCKING_STATUSES
from apps.products.services import can_manage_product, current_ownership

from .models import Conversation, Listing, ListingPhoto, Message, Offer, Order, Review, SellerProfile

L, O = Listing.Status, Order.Status
OPEN_ORDER = [O.AWAITING_PAYMENT, O.PAYMENT_CONFIRMED, O.HANDED_OVER, O.DISPUTED]


def ensure_seller(user, display_name, bio="") -> SellerProfile:
    if user.status != "ACTIVE" or not user.email_verified:
        raise ApiError("forbidden", "Your account must be active with a confirmed email to sell.", 403)
    profile, _ = SellerProfile.objects.get_or_create(user=user, defaults={"display_name": display_name.strip(), "bio": bio})
    if "seller" not in active_role_slugs(user):
        grant_role(user, Role.objects.get(slug="seller"))  # instant, non-privileged role
    return profile


def listing_blockers(product, user) -> list[str]:
    """Everything that currently stops this user listing this product. Empty list = eligible."""
    reasons = []
    if user.status != "ACTIVE":
        reasons.append("account_not_active")
    if not SellerProfile.objects.filter(user=user).exists():
        reasons.append("no_seller_profile")
    if not can_manage_product(user, product):
        reasons.append("not_current_owner")
    cur = current_ownership(product)
    if settings.MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP and (not cur or cur.status != "VERIFIED"):
        reasons.append("ownership_not_verified")
    if product.security_status in BLOCKING_STATUSES:
        reasons.append(f"security_status_{product.security_status.lower()}")
    if product.conflicts.filter(status="OPEN").exists():
        reasons.append("open_identity_conflict")
    if product.identity_status == "REJECTED":
        reasons.append("identity_rejected")
    if settings.LISTING_REQUIRES_VERIFIED_IDENTITY and product.identity_status != "VERIFIED":
        reasons.append("identity_not_verified")
    if product.transfers.filter(status="PENDING").exists():
        reasons.append("transfer_pending")
    if product.listings.filter(status__in=[L.ACTIVE, L.RESERVED]).exists():
        reasons.append("already_listed")
    if product.orders.filter(status__in=OPEN_ORDER).exists():
        reasons.append("order_in_progress")
    return sorted(set(reasons))


def create_listing(user, product, data) -> Listing:
    if data["currency"] not in settings.MARKETPLACE_CURRENCIES:
        raise ApiError("validation_error", "Unsupported currency.", 400, {"currency": ["Unsupported currency."]})
    blockers = [b for b in listing_blockers(product, user) if b != "already_listed"]
    if blockers:
        raise ApiError("not_eligible", "This product can't be listed right now.", 409, {"reasons": blockers})
    cur = current_ownership(product)
    return Listing.objects.create(product=product, seller=user, title=data["title"], description=data["description"], price=data["price"],
                                  currency=data["currency"], condition=data.get("condition") or product.condition, country=data["country"],
                                  city=data.get("city", ""), payout_phone=data.get("payout_phone", ""))


@transaction.atomic
def publish_listing(listing, user) -> Listing:
    listing = Listing.objects.select_for_update().get(pk=listing.pk)
    if listing.seller_id != user.pk:
        raise ApiError("not_found", "Listing not found.", 404)
    moderated = listing.status == L.SUSPENDED and listing.suspended_reason == "moderation"
    if listing.status not in (L.DRAFT, L.WITHDRAWN, L.SUSPENDED) or moderated:
        raise ApiError("conflict", "This listing can't be published from its current state.", 409)
    blockers = listing_blockers(listing.product, user)
    if blockers:
        raise ApiError("not_eligible", "This product can't be listed right now.", 409, {"reasons": blockers})
    try:
        listing.status, listing.published_at, listing.suspended_reason = L.ACTIVE, timezone.now(), ""
        listing.save()
    except IntegrityError:
        raise ApiError("not_eligible", "This product can't be listed right now.", 409, {"reasons": ["already_listed"]})
    life.record(listing.product, EventKind.LISTED, "Listed for sale", visibility="OWNER", actor=user)
    audit(user, "listing.published", listing, None)
    from apps.ai.risk import scan_listing
    scan_listing(listing)  # flags for moderators only; never blocks or notifies the seller
    return listing


def add_photo(listing, upload, position=0):
    if listing.photos.count() >= 8:
        raise ApiError("validation_error", "A listing can have up to 8 photos.", 400)
    if upload.size > 5 * 1024 * 1024:
        raise ApiError("validation_error", "Photos must be 5 MB or smaller.", 400)
    try:
        img = Image.open(upload)
        img.verify()
        upload.seek(0)
        img = Image.open(upload)
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ApiError("validation_error", "Upload a JPEG, PNG or WebP image.", 400)
    if img.format not in PHOTO_FORMATS:
        raise ApiError("validation_error", "Upload a JPEG, PNG or WebP image.", 400)
    img = img.convert("RGB")
    img.thumbnail((1600, 1600))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85, optimize=True)
    photo = ListingPhoto(listing=listing, position=position)
    photo.image.save("photo.jpg", ContentFile(buf.getvalue()), save=True)
    return photo


def on_security_changed(product, reason):
    """A blocking security state suspends live listings and stops anything mid-flight. Called by trust.services."""
    from apps.lifecycle.services import block_pending_transfers

    for lst in product.listings.filter(status__in=[L.ACTIVE, L.RESERVED, L.DRAFT]):
        if lst.status != L.DRAFT:
            lst.status, lst.suspended_reason = L.SUSPENDED, reason
            lst.save(update_fields=["status", "suspended_reason", "updated_at"])
            notify(lst.seller, "marketplace", "Listing suspended", f"Your listing '{lst.title}' was suspended because the product's security status needs review.", email=True)
    for order in product.orders.filter(status__in=OPEN_ORDER):
        cancel_order(order, None, reason="product_security_hold", notify_parties=True)
    block_pending_transfers(product, reason)
    Offer.objects.filter(listing__product=product, status="PENDING").update(status="DECLINED")


def on_ownership_changed(product):
    """Ownership moved: the previous owner's live listings and offers are no longer valid."""
    cur = current_ownership(product)
    for lst in product.listings.filter(status__in=[L.ACTIVE, L.RESERVED, L.DRAFT]):
        if cur and cur.owner_user_id == lst.seller_id:
            continue
        lst.status = L.WITHDRAWN if lst.status != L.RESERVED else L.SOLD
        lst.save(update_fields=["status", "updated_at"])
    Offer.objects.filter(listing__product=product, status="PENDING").exclude(listing__seller=cur.owner_user if cur else None).update(status="EXPIRED")


def _live(listing):
    if listing.status != L.ACTIVE:
        raise ApiError("listing_unavailable", "This listing isn't available.", 409)
    if listing.product.security_status in BLOCKING_STATUSES:
        raise ApiError("listing_unavailable", "This listing isn't available.", 409)
    if settings.MARKETPLACE_REQUIRE_VERIFIED_OWNERSHIP:
        cur = current_ownership(listing.product)
        if not cur or cur.status != "VERIFIED":
            raise ApiError("listing_unavailable", "The seller's ownership evidence must be verified before this product can be sold.", 409)


@transaction.atomic
def make_offer(listing, buyer, amount, message=""):
    listing = Listing.objects.select_for_update().get(pk=listing.pk)
    _live(listing)
    if buyer.pk == listing.seller_id:
        raise ApiError("forbidden", "You can't make an offer on your own listing.", 403)
    if Decimal(amount) <= 0:
        raise ApiError("validation_error", "Enter an amount above zero.", 400, {"amount": ["Enter an amount above zero."]})
    try:
        offer = Offer.objects.create(listing=listing, buyer=buyer, amount=amount, message=message)
    except IntegrityError:
        raise ApiError("conflict", "You already have a pending offer on this listing.", 409)
    notify(listing.seller, "marketplace", "New offer", f"{buyer.username} offered {amount} {listing.currency} for '{listing.title}'.")
    return offer


def upfront_available(currency: str, payout_phone: str = "", amount=None) -> bool:
    """IntaSend must be able to collect and automatically disburse this eligible order."""
    if not settings.MARKETPLACE_ONPLATFORM_PAYMENTS or not settings.INTASEND_AUTO_PAYOUTS or not payout_phone:
        return False
    if amount is not None and Decimal(amount) < Decimal("10"):
        return False  # IntaSend MPESA-B2C minimum payout is KES 10.
    from apps.payments.providers import enabled_providers
    provider = enabled_providers().get("intasend")
    return bool(provider and currency in provider.currencies)


@transaction.atomic
def set_payment_method(order_id, user, method: str):
    """Buyer chooses: DELIVERY (pay the seller when the device is handed over) or UPFRONT (pay now through HAKIO's provider)."""
    from apps.payments.models import Payment
    o = _order_for(order_id, user, "buyer")
    if o.status != O.AWAITING_PAYMENT:
        raise ApiError("conflict", "You can only change how you pay before the order is paid.", 409)
    if Payment.objects.filter(order=o, status__in=["PENDING", "SUCCEEDED"]).exists():
        raise ApiError("conflict", "A payment for this order is already in progress. Wait for it to finish first.", 409)
    if method == "DELIVERY":
        o.payment_mode = Order.Mode.DIRECT
    elif method == "UPFRONT":
        if not upfront_available(o.currency, o.listing.payout_phone, o.price):
            raise ApiError("onplatform_payments_disabled", "Paying now isn't available for this order. Pay the seller on delivery.", 403)
        o.payment_mode = Order.Mode.PLATFORM
    else:
        raise ApiError("validation_error", "Choose a payment method.", 400)
    o.save(update_fields=["payment_mode"])
    audit(user, "order.payment_method", o, None, method=method)
    return o


@transaction.atomic
def _create_order(listing, buyer, price) -> Order:
    listing.status = L.RESERVED
    listing.save(update_fields=["status", "updated_at"])
    mode = Order.Mode.PLATFORM if upfront_available(listing.currency, listing.payout_phone, price) else Order.Mode.DIRECT
    try:
        order = Order.objects.create(listing=listing, product=listing.product, buyer=buyer, seller=listing.seller, price=price,
                                     currency=listing.currency, payment_mode=mode)
    except IntegrityError:
        raise ApiError("listing_unavailable", "This listing isn't available.", 409)
    Offer.objects.filter(listing=listing, status="PENDING").exclude(buyer=buyer).update(status="DECLINED")
    notify(listing.seller, "marketplace", "New order", f"{buyer.username} is buying '{listing.title}' for {price} {listing.currency}.", email=True)
    notify(buyer, "marketplace", "Order created", "Choose how to pay: pay the seller on delivery, or pay now with M-Pesa if offered. Ownership transfers only after you confirm you've received the device.")
    audit(buyer, "order.created", order, None)
    return order


@transaction.atomic
def buy_now(listing, buyer) -> Order:
    listing = Listing.objects.select_for_update().get(pk=listing.pk)
    _live(listing)
    if buyer.pk == listing.seller_id:
        raise ApiError("forbidden", "You can't buy your own listing.", 403)
    if buyer.status != "ACTIVE":
        raise ApiError("forbidden", "Your account can't place orders.", 403)
    return _create_order(listing, buyer, listing.price)


@transaction.atomic
def respond_offer(offer, seller, accept):
    offer = Offer.objects.select_for_update().select_related("listing").get(pk=offer.pk)
    listing = Listing.objects.select_for_update().get(pk=offer.listing_id)
    if listing.seller_id != seller.pk or offer.status != "PENDING":
        raise ApiError("not_found", "Offer not found.", 404)
    if not accept:
        offer.status = "DECLINED"
        offer.save(update_fields=["status"])
        notify(offer.buyer, "marketplace", "Offer declined", f"Your offer on '{listing.title}' was declined.")
        return offer, None
    _live(listing)
    offer.status = "ACCEPTED"
    offer.save(update_fields=["status"])
    return offer, _create_order(listing, offer.buyer, offer.amount)


def cancel_order(order, by_user, reason="", notify_parties=True):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status in (O.COMPLETED, O.CANCELLED):
        raise ApiError("conflict", "This order is already closed.", 409)
    if by_user is not None:
        if by_user.pk not in (order.buyer_id, order.seller_id):
            raise ApiError("not_found", "Order not found.", 404)
        if order.payment_mode == Order.Mode.PLATFORM and order.payments.filter(status="SUCCEEDED").exists():
            raise ApiError("conflict", "This order was paid through HAKIO, so it can't be cancelled here. Open a dispute and HAKIO staff will arrange the refund.", 409)
        if order.status in (O.HANDED_OVER, O.DISPUTED):
            raise ApiError("conflict", "Use a dispute once the product has been handed over.", 409)
    order.status, order.cancel_reason = O.CANCELLED, (reason or "cancelled_by_party")[:200]
    order.save(update_fields=["status", "cancel_reason"])
    listing = order.listing
    if listing.status == L.RESERVED:
        listing.status = L.ACTIVE if not order.product.is_blocked else L.SUSPENDED
        listing.save(update_fields=["status", "updated_at"])
    if notify_parties:
        for u in (order.buyer, order.seller):
            notify(u, "marketplace", "Order cancelled", f"The order for '{listing.title}' was cancelled.")
    audit(by_user, "order.cancelled", order, None, reason=reason)
    return order


def _order_for(order_id, user, role=None):
    o = Order.objects.select_for_update().select_related("listing", "product").filter(pk=order_id).first()
    if not o or user.pk not in (o.buyer_id, o.seller_id):
        raise ApiError("not_found", "Order not found.", 404)
    if role == "seller" and user.pk != o.seller_id or role == "buyer" and user.pk != o.buyer_id:
        raise ApiError("forbidden", "Only the %s can do this." % role, 403)
    return o


@transaction.atomic
def seller_confirm_payment(order_id, user):
    o = _order_for(order_id, user, "seller")
    if o.status != O.AWAITING_PAYMENT:
        raise ApiError("conflict", "Payment can't be confirmed in this state.", 409)
    if o.payment_mode == Order.Mode.PLATFORM:
        raise ApiError("forbidden", "This order is paid through HAKIO; the payment provider confirms it.", 403)
    o.status, o.payment_confirmed_at = O.PAYMENT_CONFIRMED, timezone.now()
    o.save(update_fields=["status", "payment_confirmed_at"])
    notify(o.buyer, "marketplace", "Seller confirmed your payment", "Arrange handover. Confirm receipt in HAKIO once you have the device.")
    audit(user, "order.payment_confirmed", o, None)
    return o


@transaction.atomic
def seller_report_handover(order_id, user):
    o = _order_for(order_id, user, "seller")
    if o.status != O.PAYMENT_CONFIRMED:
        raise ApiError("conflict", "Confirm payment before reporting handover.", 409)
    o.status, o.handed_over_at = O.HANDED_OVER, timezone.now()
    o.save(update_fields=["status", "handed_over_at"])
    notify(o.buyer, "marketplace", "Seller reports handover", "Check the device matches the HAKIO passport (HAKIO ID and serial), then confirm receipt.", email=True)
    return o


@transaction.atomic
def buyer_confirm_receipt(order_id, user):
    """The only path that moves ownership for a sale: explicit buyer confirmation after seller handover."""
    from apps.lifecycle.models import OwnershipTransfer
    from apps.lifecycle.services import accept_transfer, create_transfer

    o = _order_for(order_id, user, "buyer")
    if o.status != O.HANDED_OVER:
        raise ApiError("conflict", "The seller hasn't reported handover yet.", 409)
    if o.product.is_blocked:
        raise ApiError("transfer_blocked", "This product's security status is unresolved, so ownership can't move.", 409)
    t = create_transfer(o.product, o.seller, o.buyer, note="Marketplace order", order=o)
    accept_transfer(t, o.buyer, via_order=True)
    o.status, o.completed_at = O.COMPLETED, timezone.now()
    o.save(update_fields=["status", "completed_at"])
    listing = o.listing
    listing.status = L.SOLD
    listing.save(update_fields=["status", "updated_at"])
    for u in (o.buyer, o.seller):
        notify(u, "marketplace", "Sale completed", f"Ownership of {o.product.hakio_id} moved to {o.buyer.username}. You can now leave a review.")
    audit(user, "order.completed", o, None)
    return o


@transaction.atomic
def open_dispute(order_id, user, reason):
    from .models import OrderDispute
    o = _order_for(order_id, user)
    if o.status in (O.COMPLETED, O.CANCELLED, O.AWAITING_PAYMENT):
        raise ApiError("conflict", "A dispute can only be opened on an order that's in progress after payment.", 409)
    o.status = O.DISPUTED
    o.save(update_fields=["status"])
    d = OrderDispute.objects.create(order=o, opened_by=user, reason=reason)
    other = o.seller if user.pk == o.buyer_id else o.buyer
    notify(other, "marketplace", "A dispute was opened on your order", reason[:200], email=True)
    audit(user, "dispute.opened", d, None)
    return d


@transaction.atomic
def resolve_dispute(dispute, moderator, outcome, note):
    if dispute.status != "OPEN":
        raise ApiError("conflict", "Already resolved.", 409)
    if outcome not in ("CANCEL_ORDER", "RESUME_ORDER"):
        raise ApiError("validation_error", "outcome must be CANCEL_ORDER or RESUME_ORDER.", 400)
    if not note.strip():
        raise ApiError("validation_error", "A written reason is required.", 400, {"note": ["Required."]})
    o = Order.objects.select_for_update().get(pk=dispute.order_id)
    if moderator.pk in (o.buyer_id, o.seller_id):
        raise ApiError("forbidden", "You can't resolve a dispute you're party to.", 403)
    dispute.status, dispute.resolved_by, dispute.resolution, dispute.resolved_at = "RESOLVED", moderator, f"{outcome}: {note}"[:500], timezone.now()
    dispute.save()
    if outcome == "CANCEL_ORDER":
        o.status = O.PAYMENT_CONFIRMED  # transient so cancel_order accepts it
        o.save(update_fields=["status"])
        cancel_order(o, None, reason="dispute_resolved")
    else:
        o.status = O.HANDED_OVER if o.handed_over_at else (O.PAYMENT_CONFIRMED if o.payment_confirmed_at else O.AWAITING_PAYMENT)
        o.save(update_fields=["status"])
    for u in (o.buyer, o.seller):
        notify(u, "marketplace", "Dispute resolved", note[:200], email=True)
    audit(moderator, "dispute.resolved", dispute, None, outcome=outcome)
    return dispute


@transaction.atomic
def leave_review(order_id, user, rating, comment=""):
    o = _order_for(order_id, user)
    if o.status != O.COMPLETED:
        raise ApiError("conflict", "You can review once the sale is complete.", 409)
    if not 1 <= int(rating) <= 5:
        raise ApiError("validation_error", "Rating must be 1 to 5.", 400, {"rating": ["Rating must be 1 to 5."]})
    reviewee, role = (o.seller, Review.Role.SELLER) if user.pk == o.buyer_id else (o.buyer, Review.Role.BUYER)
    try:
        return Review.objects.create(order=o, reviewer=user, reviewee=reviewee, reviewee_role=role, rating=int(rating), comment=comment)
    except IntegrityError:
        raise ApiError("conflict", "You've already reviewed this order.", 409)


def seller_rating(user):
    agg = Review.objects.filter(reviewee=user, reviewee_role="SELLER").aggregate(avg=Avg("rating"), n=Count("id"))
    return {"average": round(agg["avg"], 2) if agg["avg"] else None, "count": agg["n"]}


def conversation_for(listing, buyer):
    c, _ = Conversation.objects.get_or_create(listing=listing, buyer=buyer, defaults={"seller": listing.seller})
    return c


def send_message(conv, sender, body):
    if sender.pk not in (conv.buyer_id, conv.seller_id):
        raise ApiError("not_found", "Conversation not found.", 404)
    body = body.strip()
    if not body:
        raise ApiError("validation_error", "Write a message first.", 400)
    m = Message.objects.create(conversation=conv, sender=sender, body=body[:2000])
    conv.last_message_at = m.created_at
    conv.save(update_fields=["last_message_at"])
    other = conv.seller if sender.pk == conv.buyer_id else conv.buyer
    notify(other, "message", "New message", f"{sender.username}: {body[:80]}")
    from apps.ai.risk import scan_message
    if scan_message(conv.listing, body):
        notify(other, "security", "Be careful with this message", "It mentions an advance, untraceable or fee-based payment. HAKIO never asks for these. Only pay after you've checked the device against its passport.")
    return m
