# HAKIO frontend redesign

This frontend refresh uses a premium hybrid visual direction: a product-led public website, an image-rich marketplace, and a clean workspace/dashboard.

## What changed

- Reworked the public landing page with a photographic hero, product storytelling, the five HAKIO areas, trust messaging and clear calls to action.
- Updated the public navigation and footer styling.
- Added a split photographic layout to authentication pages while preserving their existing forms and handlers.
- Refreshed the authenticated application shell with a cleaner workspace sidebar and wider content area.
- Redesigned the dashboard presentation while retaining the existing account, roles, organization and product data.
- Added marketplace hero imagery and laptop/smartphone fallback images for listings that do not have uploaded photos.
- Improved product collection cards and the public product lookup/passport presentation.
- Updated the theme to HAKIO forest, deep forest, cream, mint and amber colours.

## Preserved

- Existing React routes and page components.
- Existing Django API endpoints and request payloads.
- Existing authentication, registration, email verification and permissions flows.
- Existing marketplace, product, transfer, verification, billing and staff functionality.
- Existing translation hooks and language switcher.

No backend files, API contracts, database models or authentication logic were intentionally changed.

## Run locally

From the `frontend` directory:

```powershell
npm install
npm run dev
```

Use the same backend and environment configuration you already use for HAKIO. The photo imagery is loaded from Unsplash URLs, so an internet connection is required for those photographs to appear. User-uploaded listing photos continue to take precedence over the marketplace fallback images.

## Validation note

A production build could not be completed in the packaging environment because npm dependencies could not be fetched from the registry (network/DNS unavailable). Run `npm install` and `npm run build` on your development machine to validate the build there.
