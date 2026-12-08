# Deployment (Docker Compose)

Needs a Linux server with Docker, a domain pointing at it, and HTTPS in front of port 8080.

1. `cp .env.example .env` (DB password, `APP_DOMAIN`) and `cp backend/.env.example backend/.env` (fill every value;
   `SECRET_KEY` from `python -c "import secrets;print(secrets.token_urlsafe(64))"`; DATABASE_URL must use the same
   password as `.env`; `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_URL` = your https URL).
2. `docker compose up -d --build` (runs migrations, creates the cache table, collects static files).
3. HTTPS: put Caddy/Traefik/your host's proxy in front of `web` (port 8080), forwarding `Host`. Example Caddyfile:
   `app.YOURDOMAIN.com { reverse_proxy localhost:8080 }`. The app sets Secure cookies and HSTS, so plain HTTP won't work.
4. `docker compose exec backend python manage.py createsuperuser`, then
   `docker compose exec backend python manage.py assign_role you@YOURDOMAIN.com super_admin`.
5. `docker compose exec backend python manage.py send_test_email you@gmail.com` (see EMAIL_SMTP.md).
6. Cron: every 5 min `docker compose exec -T backend python manage.py reconcile_payments`; nightly `deploy/backup.sh` (back up the `private` volume too); daily `docker compose exec -T backend python manage.py purge_unverified`.
7. Verify: `https://app.YOURDOMAIN.com/api/v1/health/`, `/api/v1/docs/` (Swagger; restrict it in nginx if you prefer),
   then register, receive the code, sign in.

Before going live run `python manage.py check --deploy` (should list only HSTS-preload advice). Media (profile photos)
is a Docker volume shared with nginx; back it up with the database. Staff admin lives at `/django-admin/`: restrict by
IP or VPN in your proxy and give staff accounts the least privilege. Monitoring: watch container logs (JSON-less, one
line per request), `/api/v1/health/`, failed `email_delivery_records`, and spikes in `security_events`
(`login_failed`, `refresh_token_reuse_detected`). Scale: add gunicorn workers first; the DB-backed cache keeps rate
limits correct across workers (move to Redis via `CACHE_URL` when traffic grows).
Upgrade: `git pull && docker compose up -d --build` (migrations run on start).

## Platform additions
* **Volumes:** `media` (avatars, listing photos; nginx serves read-only) and `private` (evidence, receipts; backend only). Back up both plus Postgres.
* **Payments:** set provider variables in `backend/.env` only after reading `PAYMENTS.md`. Without them the platform runs with payments honestly disabled.
* **First staff:** `assign_role you@YOURDOMAIN.com super_admin`, then use the Staff console (`/app/staff`) to assign roles to reviewers: `security_officer`
  (reports, conflicts), `verification_officer` (identity/ownership evidence, organizations), `inspector`/`verification_partner` (authenticity), `marketplace_moderator`,
  `platform_admin` (plans, refunds). Grant these sparingly; there are no default staff.
* **Public URLs:** `PUBLIC_API_URL` and `FRONTEND_URL` must be your https origin; QR codes encode `FRONTEND_URL/p/<HAKIO ID>`.
* Rate limits are per IP and user via the DB cache; keep `NUM_PROXIES=1` behind nginx.
