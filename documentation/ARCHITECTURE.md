# Architecture

Modular monolith. Each Django app owns one concern and talks to others through services, not each other's views.

| App | Owns |
|---|---|
| accounts | User, UserProfile, UserConsent, LoginAttempt, PrivacyRequest; registration, profile, status changes |
| authentication | EmailOTP, UserSession, PasswordResetToken; OTP, tokens, login, reset, recovery, sessions |
| organizations | Organization, OrganizationMember, OrganizationRole, OrganizationVerification, OrganizationDocument |
| access | Permission, Role, RolePermission, UserRole, RoleRequest (platform RBAC; catalog in `access/catalog.py`) |
| verification | IdentityVerification (+Evidence, Events): human identity, kept separate from email and products |
| notifications | Notification, NotificationPreference, EmailDeliveryRecord; email provider abstraction and templates |
| audit | AuditLog (append-only), SecurityEvent (per-user activity feed) |
| products | Brand, ProductModel, Product (HAKIO ID + 4 independent statuses), ProductIdentifier, OwnershipRecord, ProductEvidence, SecurityStatusEvent; registration, passport/QR, staff verification |
| lifecycle | LifecycleEvent (append-only), OwnershipTransfer; org-asserted supply-chain events, transfers |
| trust | SecurityReport, ReportEvidence, Appeal, IdentityConflict, ConflictEvidence, InvestigationCase, ProductFlag; derives the security status |
| marketplace | SellerProfile, Listing(+Photo), Offer, Order, OrderDispute, Review, Conversation/Message, ListingReport |
| payments | Plan, Subscription, Payment, PaymentEvent, Refund; provider abstraction (M-Pesa, Stripe) |

## Separate kinds of "verified"
Email (`User.email_verified_at`), phone (never verified, stored for contact), identity (`IdentityVerification`),
organization (`OrganizationVerification`), and, later, product identity/authenticity/ownership/security. The API
(`GET /verification/status/`) returns them as distinct objects; there is no combined flag anywhere.

## Authentication design
* **Access token**: JWT, 15 min, held in JavaScript memory only. Carries `sid` (session id).
* **Refresh token**: JWT in an `HttpOnly; Secure; SameSite=Lax` cookie scoped to `/api/v1/auth/`.
  Refresh endpoints also require header `X-HAKIO-Client: web` (CSRF defence; CORS only allows the app origin).
* **UserSession** row per device stores the SHA-256 of the current refresh `jti`. Every refresh rotates it.
  Replaying an already-rotated token revokes the session (theft signal); a 5-second grace window absorbs
  two-tab races. Logout, password change/reset, email change, suspension and deactivation revoke sessions.
* Every request re-checks that the session is alive and the account status allows access, so revocation and
  suspension are immediate, not "at token expiry".
* Reload persistence: the SPA calls `/auth/refresh/` on start (single-flight) to restore the user.

## OTP design
6 digits from `secrets.randbelow`; stored as HMAC-SHA256 (server secret + per-code salt, so a database leak
alone can't be brute-forced); 10-minute expiry (`OTP_TTL_MINUTES`); 5 attempts then locked; 60 s resend cooldown;
max 6 codes/hour per account+purpose; new code supersedes older ones; used codes are dead; per-IP and per-email
throttles; plaintext only in the outgoing email. Purposes: REGISTRATION, PASSWORD_RESET, EMAIL_CHANGE, ACCOUNT_RECOVERY.

## Account-enumeration policy
Unknown-vs-known email is indistinguishable for: registration (always 202; an existing owner gets a notice email),
resend, forgot-password, recover, email-change, organization invites, and verify (unknown => `invalid_code`).
Documented residual leaks: usernames are public so "username taken" is shown; during an SMTP outage a *new*
registration returns 503 while an existing address returns 202; `email_not_verified`/`account_suspended` are only
returned after the correct password is supplied; `code_expired`/`too_many_attempts` imply the email has a recent code.
A never-verified account that is re-registered is replaced, which blocks pre-registration hijacking.

## Roles
Platform roles (`access/catalog.py`): self-service (`consumer`, `product_owner`, `buyer`, `seller`: instant) and
industry roles (approval by `roles.approve_requests`). Staff roles can't be requested and are assigned by
`roles.assign` holders, except platform-scope roles which require a super administrator. Nobody assigns their own
roles or reviews their own request. Organization roles (owner > admin > manager > employee) use rank rules: you can
only grant or change roles strictly below your own, and can't touch yourself. Everything is enforced in Django.

## Database (PostgreSQL, UUID keys)
Tables: users, user_profiles, user_consents, login_attempts, privacy_requests, email_verification_otps,
user_sessions, password_reset_tokens, organizations, organization_roles, organization_members,
organization_verifications, organization_documents, permissions, roles, role_permissions, user_roles,
role_requests, identity_verifications, verification_evidence, verification_events, notifications,
notification_preferences, email_delivery_records, audit_logs, security_events.
Key constraints: case-insensitive unique email and username; one active user_role per (user, role); one pending
role request per (user, role); one membership per (org, user); unique registration number per country; partial
unique indexes where noted. `user_contacts` was folded into `user_profiles`/`email_verification_otps` (YAGNI).
Personal data lives in accounts/profiles; future product records should reference users by id only and use
`SET_NULL`/snapshot fields so history survives account deletion. Retention: `manage.py purge_unverified` (cron).

## Future integration points
Add apps (`products`, `marketplace`, `payments`) that depend on `accounts`/`organizations`/`access`. Use
`PlatformPermission("...")` and `member_can(...)` for authorization, `audit(...)` for trails, and add
permissions to `access/catalog.py`. Email providers: implement `BaseEmailProvider`, set `EMAIL_PROVIDER`.


## Platform design (Identity, Trust, Lifecycle, Marketplace, Commerce)

**Four independent product facts** (never merged): identity (UNVERIFIED > PENDING_REVIEW > VERIFIED/REJECTED, set by staff), authenticity
(NOT_ASSESSED unless an inspector/partner examined the device; method is PHYSICAL_INSPECTION or PARTNER_ATTESTATION; **there is no manufacturer
integration and none is claimed**), ownership (CLAIMED at registration, VERIFIED only by staff after accepted evidence), security.

**HAKIO ID vs manufacturer identifiers.** `HKO-XXXX-XXXX-XXXX` is random (55 bits) with a check character; serial/IMEI live in `ProductIdentifier`
with a database-level unique constraint on (kind, normalized value), so a physical identifier can't back two identities. IMEIs are Luhn-checked,
junk serials rejected. Identifiers are immutable through user endpoints. Registering an existing identifier never creates a second identity: it
opens an `IdentityConflict`, the existing record stays untouched, the product becomes DISPUTED and the holder is told (without the claimant's identity).

**Security status is derived, not set.** `trust.services.compute_status` recomputes from open reports/conflicts/cases with priority THEFT_CONFIRMED >
REPORTED_STOLEN > REPORTED_LOST > DISPUTED > UNDER_REVIEW > RECOVERED > CLEAR, writes a `SecurityStatusEvent`, and on any blocking state suspends live
listings, cancels in-flight orders, blocks pending transfers and declines open offers. A stolen *allegation* is shown publicly only as a neutral "open
security notice"; "theft confirmed" is public only after staff confirm. Third-party flags never change status (anyone could otherwise freeze a stranger's sale);
staff review them and may open a case. Appeals need a different reviewer (four-eyes). Reporter identity is visible to staff only.

**Ownership moves in exactly three ways:** accepted transfer (recipient must accept; eligibility rechecked at acceptance), completed marketplace order
(seller confirms payment -> seller reports handover -> buyer confirms receipt), or staff conflict resolution. Confirmed-stolen/blocked products fail all three.

**Lifecycle trust labels.** Every event carries its source: owner (unverified), verified organization of a permitted type (MANUFACTURER may assert
MANUFACTURED etc.), staff, system. Org events require `org.lifecycle.write`, a VERIFIED organization and the right organization type. Events are append-only.

**Payments** (see PAYMENTS.md): provider abstraction, idempotency keys, event log keyed for replay safety, amount verification, STK Query confirmation,
reconciliation job, refund workflow with four-eyes and real external references. No funds are held by default.

**Privacy.** Public passports expose model, masked identifiers (last 4), four statuses, public timeline entries and counts only: no names, emails,
owners or reporters. Evidence lives in `PRIVATE_MEDIA_ROOT` (no public URL), is re-encoded/validated by content, and is served only via authorised views
with `no-store`, `nosniff` and a sandboxing CSP.

**Rollback discipline.** State changes that must survive an error (OTP attempt counts, conflict records, expired/blocked transfers, FAILED payments,
revoked sessions) are committed before the error is raised. Several real bugs of this class were found by the tests and fixed (see SECURITY.md).
