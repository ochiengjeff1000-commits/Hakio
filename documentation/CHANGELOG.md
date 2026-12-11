# Change log (initial build; all files are new)
Created: `backend/` (config, 8 apps, migrations, 126 tests, Dockerfile, entrypoint, `.env.example`),
`frontend/` (Vite/React/TS app: 16 pages, UI kit, auth context, API client, 51 tests, Dockerfile, nginx conf, logo assets),
`deploy/backup.sh`, `docker-compose.yml`, `.env.example`, `.gitignore`, `README.md`, `documentation/*`.
Modified: none. Deleted: none. No prior repository existed, so nothing was preserved or replaced.
Logo: `frontend/public/hakio-logo.png` is the supplied logo with surrounding white margin trimmed and resized (artwork,
colours and proportions untouched); `hakio-logo-original.png` is the trimmed full-resolution copy; the favicon/app icon
is a crop of the shield mark from the same file.


## Platform build (Identity, Trust, Lifecycle, Marketplace, Commerce)
Created: backend apps `products`, `lifecycle`, `trust`, `marketplace`, `payments` (models, services, APIs, migrations), `common/storage.py` (private uploads),
`common/helpers.py`, commands `reconcile_payments`, `send_test_email`; tests `test_products`, `test_trust`, `test_transfers_lifecycle`, `test_marketplace`,
`test_payments`, `test_email_tools` + `tests/fake_provider.py` (test only); frontend pages Passport, Marketplace, Products, ProductDetail, Sell, Orders, Messages,
Billing, Staff, components `Statuses`, hooks `useFetch`; docs `PAYMENTS.md`.
Modified (existing behaviour preserved, all 126 original tests still pass): `access/catalog.py` (new permissions/roles), organization role permissions,
`organizations`/`verification` upload fields moved to private storage (migrations), settings/env examples, URLs, layouts/navigation/landing/dashboard, nginx/compose
(private volume), existing docs. Deleted: none.
Totals: backend 232 tests, frontend 69 tests.


## AI, languages, QR scanning
Created: backend app `ai` (Groq client, services, scam-signal rules, translation bundles, support knowledge base, commands `translate_locales`), `notifications/email_i18n.py`,
tests `test_ai.py` + `tests/fake_ai.py` (test only); frontend `i18n/` (provider, 6 hand-written bundles, extractor), `LanguageSwitcher`, `AIBits`, `Scan`, `Staff` AI aids, web manifest; `AI_AND_LANGUAGES.md`.
Modified: language list (9 -> 51), profile language field length, landing/dashboard/auth/marketplace/passport pages (translatable), verification-code email templates, marketplace publish/message hooks,
moderation queue (risk signals), settings/env examples. All earlier tests still pass. Deleted: none. Totals: backend 268 tests, frontend 91 tests.

## Dark/light theme, live chat, admin overview, full translation sweep
- Light/Dark toggle (remembered, follows system by default). Decorative arrows, glyphs and nav icons removed. Remote images replaced by local optimised ones (production CSP blocks remote images).
- Chat polls every 3 s (list every 8 s), optimistic send, retry, "Seen", unread badge; reads have their own throttle so polling cannot lock you out.
- Admin console renamed and given an Overview tab; `make_admin` command; "Back to home page" link in the app.
- ~470 more strings wrapped in `t()`. Hand-written bundles keep priority; new text is filled from the server's cached AI translation (`python manage.py translate_locales --lang sw fr es pt ar hi`).
- nginx upload limit raised to 6 MB to match the app's 5 MB file limit.
