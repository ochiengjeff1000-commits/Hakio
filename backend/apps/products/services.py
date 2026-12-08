import re
import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.db.models.functions import Lower

from apps.audit.services import audit
from apps.common.exceptions import ApiError
from apps.lifecycle import services as life
from apps.lifecycle.models import EventKind
from apps.notifications.services import notify
from apps.organizations.models import Organization, OrganizationMember

from .models import (Brand, IdentifierKind, OwnershipRecord, Product, ProductIdentifier, ProductModel, Category)

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford base32: no I, L, O, U
HAKIO_ID_RE = re.compile(r"^HKO-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$")
FAKE_SERIALS = {"UNKNOWN", "NA", "NONE", "NULL", "TEST", "SERIAL", "SERIALNUMBER", "TOBEFILLEDBYOEM", "DEFAULTSTRING", "SYSTEMSERIALNUMBER", "123456789"}


def _check_char(body: str) -> str:
    return ALPHABET[sum(ALPHABET.index(c) * (i + 1) for i, c in enumerate(body)) % 32]


def generate_hakio_id() -> str:
    """HAKIO ID: 55 random bits + check character. Random (not sequential) so IDs can't be enumerated."""
    for _ in range(10):
        body = "".join(secrets.choice(ALPHABET) for _ in range(11))
        raw = body + _check_char(body)
        code = f"HKO-{raw[:4]}-{raw[4:8]}-{raw[8:]}"
        if not Product.objects.filter(hakio_id=code).exists():
            return code
    raise RuntimeError("could not allocate a HAKIO ID")


def valid_hakio_id(code: str) -> bool:
    code = (code or "").upper()
    if not HAKIO_ID_RE.match(code):
        return False
    raw = code[4:].replace("-", "")
    return _check_char(raw[:11]) == raw[11]


def luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return total % 10 == 0


def normalize_identifier(kind: str, value: str) -> str:
    raw = re.sub(r"[\s\-]", "", (value or "").strip()).upper()
    if kind in (IdentifierKind.IMEI, IdentifierKind.IMEI2):
        if not re.fullmatch(r"\d{15}", raw) or not luhn_ok(raw):
            raise ValidationError("Enter a valid 15-digit IMEI (dial *#06# on the phone).")
        if len(set(raw)) == 1:
            raise ValidationError("That IMEI isn't valid.")
        return raw
    if kind == IdentifierKind.SERIAL:
        if not re.fullmatch(r"[A-Z0-9/]{5,32}", raw) or raw in FAKE_SERIALS or len(set(raw)) <= 2:
            raise ValidationError("Enter the real serial number printed on the device or shown in its settings.")
        return raw
    raise ValidationError("Unknown identifier type.")


def owner_label(user=None, org=None) -> str:
    return org.legal_name if org else f"@{user.username}"


def current_ownership(product):
    return product.ownerships.filter(is_current=True).select_related("owner_user", "owner_org").first()


def user_org_ids(user, perm="org.view"):
    ms = OrganizationMember.objects.filter(user=user, status="ACTIVE").select_related("role")
    return [m.organization_id for m in ms if perm in m.role.permissions]


def can_manage_product(user, product) -> bool:
    cur = current_ownership(product)
    if not cur or not user or not user.is_authenticated:
        return False
    if cur.owner_user_id and cur.owner_user_id == user.pk:
        return True
    return bool(cur.owner_org_id and cur.owner_org_id in user_org_ids(user, "org.products.manage"))


def can_view_product(user, product) -> bool:
    from apps.access.services import has_platform_permission
    if can_manage_product(user, product):
        return True
    cur = current_ownership(product)
    if cur and cur.owner_org_id and cur.owner_org_id in user_org_ids(user, "org.view"):
        return True
    return any(has_platform_permission(user, p) for p in ("products.verify_identity", "products.assess_authenticity", "trust.review_reports", "trust.resolve_conflicts"))


def _get_model(category, brand_name, model_name) -> ProductModel:
    brand = Brand.objects.filter(name__iexact=brand_name.strip()).first() or Brand.objects.create(name=brand_name.strip())
    pm = ProductModel.objects.filter(brand=brand, category=category, name__iexact=model_name.strip()).first()
    return pm or ProductModel.objects.create(brand=brand, category=category, name=model_name.strip())


def org_product_count(org) -> int:
    return OwnershipRecord.objects.filter(owner_org=org, is_current=True).count()


def register_product(user, data, request=None) -> Product:
    """Create a HAKIO identity. Raises ApiError(identifier_conflict) instead of creating a duplicate identity."""
    from apps.payments.services import org_product_limit
    from apps.trust.services import open_identity_conflict

    org = None
    if data.get("organization_id"):
        org = Organization.objects.filter(pk=data["organization_id"]).first()
        if not org or org.pk not in user_org_ids(user, "org.products.manage"):
            raise ApiError("forbidden", "You can't register products for that organization.", 403)
        limit = org_product_limit(org)
        if limit and org_product_count(org) >= limit:
            raise ApiError("plan_limit_reached", f"Your organization has reached its limit of {limit} products. Subscribe to a larger plan.", 402, {"limit": limit})
    idents = []
    for item in data["identifiers"]:
        norm = normalize_identifier(item["kind"], item["value"])
        idents.append((item["kind"], item["value"].strip(), norm))
    for kind, _, norm in idents:
        existing = ProductIdentifier.objects.select_related("product").filter(kind=kind, normalized=norm).first()
        if existing:
            if can_manage_product(user, existing.product):
                raise ApiError("already_registered_by_you", "You've already registered this product.", 409, {"product_id": str(existing.product_id)})
            conflict = open_identity_conflict(existing.product, user, kind, data.get("claim_note", ""))
            raise ApiError("identifier_conflict",
                           "This identifier is already registered to a HAKIO identity. We've opened a review so you can show your claim; "
                           "the existing record stays in place until it's resolved.", 409, {"conflict_id": str(conflict.pk)})
    # Conflict records are committed *before* the error is raised (an exception inside a transaction would undo them).
    try:
        with transaction.atomic():
            model = _get_model(data["category"], data["brand"], data["model_name"])
            product = Product.objects.create(hakio_id=generate_hakio_id(), model=model, attributes=data.get("attributes", {}),
                                             condition=data.get("condition", "GOOD"), registered_by=user)
            for kind, raw, norm in idents:
                ProductIdentifier.objects.create(product=product, kind=kind, value=raw, normalized=norm)
            OwnershipRecord.objects.create(product=product, owner_user=None if org else user, owner_org=org, owner_label=owner_label(user, org))
    except IntegrityError:  # lost a race with another registration of the same identifier
        raise ApiError("identifier_conflict", "This identifier was just registered by someone else. Submit again to open a review.", 409)
    life.record(product, EventKind.REGISTERED, "Registered on HAKIO", actor=user)
    audit(user, "product.registered", product, request, hakio_id=product.hakio_id, org=str(org.pk) if org else None)
    return product


def ownership_status(product) -> str:
    cur = current_ownership(product)
    return cur.status if cur else "NONE"


def core(product) -> dict:
    return {
        "id": str(product.id), "hakio_id": product.hakio_id, "category": product.model.category,
        "brand": product.model.brand.name, "model": product.model.name, "attributes": product.attributes,
        "condition": product.condition,
        "statuses": {
            "identity": product.identity_status, "authenticity": product.authenticity_status,
            "ownership": ownership_status(product), "security": product.security_status,
        },
        "created_at": product.created_at,
    }


def mask(value: str) -> str:
    return "•" * max(len(value) - 4, 0) + value[-4:]
