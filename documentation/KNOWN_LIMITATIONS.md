# Known limitations and what still needs your input

**Needs you**
* Domain name, cPanel mailbox password, TLS/HTTPS setup, production `SECRET_KEY`, DB password, server.
* Terms of Service / Privacy Policy text (pages are placeholders; versions in `LEGAL_VERSIONS`).
* Real SMTP delivery has **not** been tested (no credentials). Run `send_test_email`, then check spam/SPF/DKIM.
* Kenya DPA / GDPR: the data model supports consent records, privacy requests, minimisation and deactivation, but
  you need a data-protection officer/registration, retention periods and a lawful-basis review. Privacy requests
  are recorded; fulfilling export/deletion is a manual staff process for now.

**Needs real-world arrangements (the code is ready, the world isn't)**
* **M-Pesa and Stripe:** no credentials were available; both integrations are unit-tested with mocked HTTP only. Run sandbox/test-mode payments before launch.
  M-Pesa reversals are manual (see PAYMENTS.md).
* **Marketplace money:** buyers pay sellers directly. Escrow / pay-through-HAKIO and seller payouts are **not built** and would need a licence or licensed partner
  (CBK/PSP in Kenya). `MARKETPLACE_ONPLATFORM_PAYMENTS` only enables collection into your own account.
* **Manufacturer integration:** none exists. Authenticity is "Not assessed" unless your own inspectors/partners assess it. HAKIO never claims otherwise.
* **Police/insurer integration:** reports store an OB number as text; nothing verifies it automatically.
* **Staff and inspectors:** the platform has no reviewers until you appoint them. Reports, conflicts and evidence wait in queues for people.
* **Legal:** Terms/Privacy text, marketplace rules (consumer protection, prohibited items), data-protection registration, retention periods, and your liability
  position for theft confirmations are for you and your lawyer.

**AI and languages (see AI_AND_LANGUAGES.md)**
* Groq integration is tested with a fake client only: set a key, confirm model names, and try every feature once before launch. Evidence reading is off until your privacy policy allows it.
* Only six languages are hand-written (and need native review); the other 44 depend on Groq machine translation at first use. Several screens, the staff console and most emails stay English.
* Scam signals are heuristics: expect false positives/negatives; they are a moderator aid, not protection.
* The QR scanner needs a browser with `BarcodeDetector`; there's no offline mode or native app.

**Not implemented (by design or scope)**
* Bulk/CSV product import for organizations, product API keys for partners, webhooks to third parties.
* Push/SMS notifications (email and in-app only, by design), live chat sockets (messages refresh on action), image moderation, saved searches.
* Automated price/fraud scoring; staff queues are manual.
* Identity-document upload/review (models exist, no endpoints), organization document upload.
* No MFA, CAPTCHA, breached-password lookup or new-device email alerts.
* Organization invitations need an existing account. UI is English only. Photos use local disk (no CDN/object storage).
* Org legal fields can't be edited by owners (support process needed).
* Subscriptions are one-off period purchases: **no auto-renewal** (a card/M-Pesa prompt must be repeated each period).
* Staff console is functional but plain (tables of items with reason forms), not a polished back-office product.

**Verified vs not**
Tests run: backend 268 (SQLite and PostgreSQL 16), frontend 91 (Vitest/jsdom), production build, fresh-database migration, `check --deploy`, and a live gunicorn+PostgreSQL
smoke test (register -> duplicate conflict -> public passport -> QR -> provider status). Not run: Docker build (no Docker in the sandbox), real SMTP, real M-Pesa/Stripe,
browser/device testing, load and penetration testing, accessibility audit with assistive technology.
