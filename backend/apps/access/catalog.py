"""Single source of truth for platform permissions and roles. Synced idempotently after each migrate.
Privileged roles are NEVER granted automatically: only via review/assignment endpoints or the CLI."""

PERMISSIONS = {
    "accounts.view_users": "Search and view user accounts",
    "accounts.manage_status": "Suspend, reactivate or review accounts",
    "roles.assign": "Assign or revoke roles directly",
    "roles.approve_requests": "Approve or reject role requests",
    "organizations.view_all": "View all organizations",
    "organizations.review_verification": "Approve or reject organization verification",
    "verification.review_identity": "Review identity verification cases",
    "audit.view": "View audit logs",
    "marketplace.moderate": "Moderate marketplace listings, reports and disputes",
    "trust.review_reports": "Review lost/stolen reports and appeals",
    "trust.resolve_conflicts": "Resolve product identity conflicts",
    "products.verify_identity": "Verify product identity, evidence and ownership",
    "products.assess_authenticity": "Record authenticity assessments",
    "payments.view_all": "View all payments and refund requests",
    "payments.manage_refunds": "Approve, reject and record refunds",
    "plans.manage": "Create and edit subscription plans",
}

# slug: (name, description, scope, privileged, self_service, auto_approve, [permissions])
ROLES = {
    "consumer": ("Consumer", "Default account for browsing and managing your own products.", "INDIVIDUAL", False, False, True, []),
    "product_owner": ("Product Owner", "Register and manage products you own.", "INDIVIDUAL", False, True, True, []),
    "buyer": ("Buyer", "Buy products in the HAKIO Marketplace.", "INDIVIDUAL", False, True, True, []),
    "seller": ("Seller", "List products for sale in the HAKIO Marketplace.", "INDIVIDUAL", False, True, True, []),
    "manufacturer": ("Manufacturer", "Manufacturer identity partner. Requires approval.", "INDUSTRY", False, True, False, []),
    "retailer": ("Retailer", "Retail partner. Requires approval.", "INDUSTRY", False, True, False, []),
    "distributor": ("Distributor", "Distribution partner. Requires approval.", "INDUSTRY", False, True, False, []),
    "importer": ("Importer", "Importer partner. Requires approval.", "INDUSTRY", False, True, False, []),
    "repair_centre": ("Repair Centre", "Repair and maintenance partner. Requires approval.", "INDUSTRY", False, True, False, []),
    "inspector": ("Inspector", "Authorised product inspector. Requires approval.", "INDUSTRY", True, True, False, ["products.verify_identity", "products.assess_authenticity"]),
    "verification_partner": ("Verification Partner", "Authorised verification source. Requires approval.", "INDUSTRY", True, True, False, ["products.assess_authenticity"]),
    "support_staff": ("Support Staff", "HAKIO support team.", "PLATFORM", True, False, False, ["accounts.view_users"]),
    "marketplace_moderator": ("Marketplace Moderator", "HAKIO marketplace moderation.", "PLATFORM", True, False, False, ["marketplace.moderate", "accounts.view_users"]),
    "compliance_officer": ("Compliance Officer", "HAKIO compliance team.", "PLATFORM", True, False, False, ["accounts.view_users", "audit.view"]),
    "security_officer": ("Security Officer", "HAKIO security team.", "PLATFORM", True, False, False,
                         ["accounts.view_users", "accounts.manage_status", "audit.view", "trust.review_reports", "trust.resolve_conflicts"]),
    "verification_officer": ("Verification Officer", "Reviews organization and identity verification.", "PLATFORM", True, False, False,
                             ["accounts.view_users", "organizations.view_all", "organizations.review_verification",
                              "verification.review_identity", "roles.approve_requests", "products.verify_identity", "trust.resolve_conflicts"]),
    "platform_admin": ("Platform Administrator", "Operates the HAKIO platform.", "PLATFORM", True, False, False,
                       ["accounts.view_users", "accounts.manage_status", "roles.assign", "roles.approve_requests",
                        "organizations.view_all", "organizations.review_verification", "audit.view", "payments.view_all",
                        "payments.manage_refunds", "plans.manage"]),
    "super_admin": ("Super Administrator", "Full platform access. Assigned only by another super administrator or the CLI.",
                    "PLATFORM", True, False, False, list(PERMISSIONS)),
}

ORG_PERMISSIONS = ["org.view", "org.update", "org.members.view", "org.members.manage", "org.verification.submit",
                   "org.products.manage", "org.lifecycle.write", "org.billing.manage"]
# slug: (name, rank, permissions). Rank prevents members managing equals or superiors.
ORG_ROLES = {
    "owner": ("Business Owner", 4, ORG_PERMISSIONS),
    "admin": ("Organization Administrator", 3, ORG_PERMISSIONS),
    "manager": ("Organization Manager", 2, ["org.view", "org.members.view", "org.products.manage", "org.lifecycle.write"]),
    "employee": ("Organization Employee", 1, ["org.view"]),
}


def sync_catalog():
    from .models import Permission, Role, RolePermission

    perms = {}
    for code, desc in PERMISSIONS.items():
        perms[code], _ = Permission.objects.update_or_create(codename=code, defaults={"description": desc})
    for slug, (name, desc, scope, priv, self_service, auto, codes) in ROLES.items():
        role, _ = Role.objects.update_or_create(
            slug=slug,
            defaults=dict(name=name, description=desc, scope=scope, is_privileged=priv,
                          self_service=self_service, auto_approve=auto and not priv),
        )
        wanted = set(codes)
        RolePermission.objects.filter(role=role).exclude(permission__codename__in=wanted).delete()
        for code in wanted:
            RolePermission.objects.get_or_create(role=role, permission=perms[code])
