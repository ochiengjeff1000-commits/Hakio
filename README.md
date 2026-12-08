# HAKIO: product identity, trust, lifecycle, marketplace and commerce platform

Know it. Verify it. Own it. One Django + React platform with five connected areas on a shared account system:

| Area | What's implemented |
|---|---|
| **Identity** | Laptop/smartphone registration, permanent HAKIO IDs (checksummed, non-sequential), manufacturer identifiers kept separate (serial/IMEI with validation), duplicate-identifier detection, public digital passport + QR, private evidence uploads |
| **Trust** | Lost/stolen reports (allegation until staff confirm), identity-conflict cases, appeals with four-eyes review, investigations, third-party flags, derived security status (CLEAR, UNDER_REVIEW, REPORTED_LOST, REPORTED_STOLEN, THEFT_CONFIRMED, RECOVERED, DISPUTED), staff verification of identity/ownership/authenticity |
| **Lifecycle** | Append-only history, supply-chain events only from verified organizations of the right type, owner-reported events (labelled), warranty/repair/condition, ownership transfers (direct and via sale) |
| **Marketplace** | Seller profiles, listings tied to a product identity with eligibility checks, public browse, offers, orders, buyer/seller handover confirmation, disputes, reviews, messages, listing reports, moderation |
| **Commerce** | Provider abstraction; **M-Pesa Daraja STK Push** and **Stripe Checkout** integrations (inactive until you add credentials), staff-defined plans and org subscriptions with a real product-limit entitlement, idempotent payments, signed/secret-verified callbacks, reconciliation, refunds workflow |

Plus **AI assists (Groq)**: listing drafts, natural-language search, passport explainer, help assistant, staff case summaries, receipt reader, scam signals; **51 selectable languages** (6 hand-written, the rest AI-translated and cached); QR scanning. See `documentation/AI_AND_LANGUAGES.md`.

Plus the foundation: accounts, email OTP (cPanel SMTP), sessions, organizations with roles, RBAC and audit logs.

```
backend/    Django 5 + DRF, PostgreSQL, JWT sessions, email OTP        -> /api/v1/, Swagger at /api/v1/docs/
frontend/   React 18 + TypeScript + Tailwind 4 (Vite)
deploy/     backup script         docker-compose.yml  (db + backend + nginx/web)
documentation/   ARCHITECTURE, EMAIL_SMTP, DEPLOYMENT, SECURITY, KNOWN_LIMITATIONS, CHANGELOG
```

## Run it locally (about 5 minutes)

**Backend** (needs PostgreSQL; or `docker run -e POSTGRES_PASSWORD=hakio -e POSTGRES_USER=hakio -e POSTGRES_DB=hakio -p 5432:5432 postgres:16`)
```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # for local dev set DEBUG=True, DATABASE_URL=postgres://hakio:hakio@localhost:5432/hakio,
                            # EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend, NUM_PROXIES=0,
                            # ALLOWED_HOSTS=localhost, CORS_ALLOWED_ORIGINS=http://localhost:5173
python manage.py migrate && python manage.py createcachetable
python manage.py createsuperuser
python manage.py runserver   # OTP codes are printed in this terminal when using the console email backend
```
**Frontend**
```bash
cd frontend && npm install && npm run dev      # http://localhost:5173 (proxies /api to :8000)
```
**Tests**
```bash
cd backend && pytest                            # 268 tests (SQLite, no services needed)
cd backend && DATABASE_URL=postgres://... pytest --ds=config.settings_pgtest   # same suite on PostgreSQL
cd frontend && npm test && npm run build
```
Create your first staff member: `python manage.py assign_role you@example.com super_admin` (the only way to
create the first super administrator; roles are never granted automatically).

## Deploy
See `documentation/DEPLOYMENT.md` (Docker Compose + HTTPS) and `documentation/EMAIL_SMTP.md` (cPanel email).

## What you must supply
Your domain, the cPanel mailbox credentials, your M-Pesa/Stripe credentials (documentation/PAYMENTS.md), a strong `SECRET_KEY`, DB password, an HTTPS terminator, and
counsel-reviewed Terms/Privacy text (the pages are placeholders). Details in `documentation/KNOWN_LIMITATIONS.md`.
