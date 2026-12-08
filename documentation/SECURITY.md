# Security controls and how they're verified

| Threat | Control | Tests |
|---|---|---|
| Password theft | Django PBKDF2, min 10 chars, common/numeric/similarity checks | test_registration, test_security_misc |
| Brute-force login | 5 failures/15 min per identifier, 30/IP, throttles; timing equalised for unknown users | test_authentication |
| OTP guessing | 5 attempts (committed before error is raised), lock, HMAC hashes, cooldown, hourly cap, throttles | test_otp |
| OTP replay | single use, superseded on reissue | test_otp |
| Account enumeration | identical responses (see ARCHITECTURE) | test_registration, test_authentication, test_organizations |
| Pre-registration hijack | re-registering a never-verified email replaces the account | test_registration |
| Session hijack / token theft | short access token, rotating refresh with reuse detection, HttpOnly cookie, revocation | test_authentication |
| CSRF on cookie endpoints | SameSite=Lax + custom header + strict CORS | test_authentication |
| Privilege escalation | server-side RBAC, rank rules, self-assignment/self-review blocked, privileged roles not requestable | test_permissions, test_organizations |
| Tampering with audit trail | append-only model, read-only admin | test_permissions |
| Malicious uploads | Pillow re-encode to JPEG, 2 MB cap, type check, metadata stripped | test_registration, test_security_misc |
| Mail abuse | rate limits, one notice/hour per address, per-account issue cap | test_otp |

| Duplicate/forged identities | DB unique (kind, normalized) + conflict workflow; HAKIO IDs random with checksum | test_products, test_trust |
| Freezing a stranger's sale | third-party flags can't change status; reports only by current owner | test_trust |
| False theft allegations | allegation shown neutrally; staff confirm with written reason; appeals by a different reviewer | test_trust |
| Stolen goods resold | blocking statuses stop listing, transfer, order completion; live listings suspended automatically | test_marketplace, test_transfers_lifecycle |
| Premature ownership transfer | needs seller payment+handover and buyer receipt; callbacks never move ownership | test_marketplace, test_payments |
| Forged payment callbacks | M-Pesa secret path + STK Query confirmation + amount check; Stripe HMAC signature with replay window | test_payments |
| Double charging / replayed callbacks | idempotency keys; unique provider event keys | test_payments |
| Sensitive file exposure | private storage with no URL, content-sniffed + re-encoded, authorised download, sandbox CSP | test_products |
| Fake supply-chain claims | only verified orgs of the right type; labelled by source; append-only | test_transfers_lifecycle |
| Staff abuse | permissions per action, written reasons, audit log, no self-review/approval, four-eyes on appeals and refunds | test_trust, test_payments, test_marketplace |
| AI misuse / leakage | redaction before prompts, withheld identities, evidence processing off by default, outputs validated, no content stored, throttles, claim filter on listing text | test_ai |
| AI-assisted wrong decisions | AI output is advisory and labelled; matching done in code; reviewers still need permission, reasons and four-eyes | test_ai, test_trust |
| Translation abuse / injection | translations validated (no HTML, placeholders preserved), generated once and cached, daily generation cap | test_ai |

Bugs found and fixed during testing: (1) the OTP attempt counter and expiry were rolled back when the error was
raised inside the transaction, making brute force free; (2) refresh-token reuse revocation was rolled back the same
way; (3) the OTP success banner was replaced by "already verified" in the UI. (4) product registration rolled back the identity-conflict record when it raised the conflict error; (5) transfer expiry/blocked outcomes were rolled back
on error; (6) a failed payment initiation record was rolled back; (7) an unconfirmed M-Pesa callback consumed the event key so the genuine callback was ignored;
(8) in the UI the security status "Clear" was wording-wise shown as "Verified", which blurred separate checks. All have regression tests.

Not built yet (see KNOWN_LIMITATIONS): MFA, CAPTCHA, breach-password checks, IP geolocation alerts.
