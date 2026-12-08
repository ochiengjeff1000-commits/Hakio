# AI (Groq) and languages

## Principle
AI **assists; people and rules decide.** Nothing here decides theft, authenticity, ownership, bans or refunds. Every AI output is labelled, nothing is stored
beyond an audit row (who/what/how long, never the prompt or answer), and with no `GROQ_API_KEY` every feature reports "not configured" and the UI hides it.

## Setup
1. Create a key in the Groq console. Set `GROQ_API_KEY` in `backend/.env`.
2. **Confirm model names** in the Groq console and set `GROQ_MODEL` (text, JSON output) and `GROQ_VISION_MODEL` (image reading). Defaults are provided but model catalogues
   change; they were not verified against your account. Untested against the live Groq API: the integration is tested with a fake client that records prompts.
3. Optional: `AI_ALLOW_EVIDENCE_PROCESSING=True` only after your privacy policy says customer documents may be processed by a third-party AI provider (Groq is US-based:
   consider cross-border transfer rules under Kenya's DPA and GDPR, and a data-processing agreement). Default is **off**.
4. Cost/abuse: public AI endpoints are throttled (`ai_public` 12/min per IP), signed-in ones (`ai_user`), staff ones (`ai_staff`). Passport explanations are cached for an hour.

## Features, where, and the guard rails
| Feature | Where | Guard rails |
|---|---|---|
| Listing assistant | Sell > New listing > "Draft with AI" | Model sees only model/specs/condition (no serial, no personal data). A code-level filter **deletes sentences** claiming "genuine/authentic/verified/inspected/not stolen/warranty" unless the record supports them. Seller edits before saving. |
| Natural-language search | Marketplace "Describe what you're looking for" | Query redacted (emails/phones/links/IDs); output validated field by field (country codes, currencies, categories, numbers); unknown keys dropped. |
| Passport explainer | Passport page "Explain this in simple words", any language | Model sees only the four statuses and counts. Instructed never to call a product safe/genuine unless statuses say so. Cached. |
| Help assistant | "Help" button | Retrieval from `apps/ai/support_kb.md`; if no article matches the model isn't called; if the model says it can't answer from the articles the user is told to contact support. Never asks for passwords/codes. |
| Case summaries | Staff > Lost/stolen reports and Identity conflicts: "AI summary" | Reporter/claimant identities withheld; free text redacted; returns summary, gaps, questions, a *draft* note. The reviewer still writes the reason; actions still need permission and four-eyes. |
| Receipt reader | Staff > Evidence: "Read receipt with AI" (off by default) | The model only **extracts** text from JPEG images; matching against registered identifiers is done in code. PDFs are never sent. |
| Scam signals | Staff > Marketplace > Risk signals | Rules first (advance/untraceable payment language, price far below the model's median with >=3 peers, links in messages, pressure wording); optional AI second opinion on listing text. Signals only queue for moderators. Recipients of a risky message get an in-app warning. Nothing blocks or punishes automatically. |
| Interface translation | Language picker | See below. |

Not built: automated moderation decisions, AI-generated ownership/authenticity verdicts, face/ID document analysis, chat over private user data. Deliberately.

## Languages
* **51 languages are selectable** (including English) (`apps/common/countries.py`, with right-to-left handling for Arabic, Persian, Urdu, Hebrew). The choice is remembered, saved to the profile, and sets `<html lang dir>`.
* **Six have hand-written bundles** shipped with the app: Kiswahili, French, Spanish, Portuguese, Arabic, Hindi (`frontend/src/i18n/locales/*.json`, 235 strings each, tested for completeness and intact placeholders).
  They were written by the developer assistant, not a professional translator: have a native speaker review them before launch.
* **All other languages** are machine-translated by Groq **on first use**, validated (placeholders kept, HTML rejected), cached in the database, labelled "Machine-translated", and editable in Django admin
  (Translation bundles; tick *reviewed*). Pre-generate with `python manage.py translate_locales --lang yo ig zu zh de` or `--all`. Without a Groq key those languages fall back to English (the page never breaks).
* **What is translated:** navigation, landing page, sign-in/registration/verification/password-reset screens, dashboard, marketplace browse and listing pages, passport page, scanner, status labels, AI widgets,
  common errors by error code, and the **verification-code emails** (hand-written for the six languages; English otherwise).
* **What is not (yet):** product registration form, orders/offers, billing, organization pages, settings, notifications, and the whole staff console remain English, as do server messages without a mapped
  error code, other emails (security alerts, notices), and user-generated content (listings, messages). To translate more: wrap text in `t("...")`, run `npm run i18n:extract`, add the six rows (a test fails until you do).
  Legal pages are placeholders in English. Right-to-left layout uses the browser's `dir`; some spacing utilities may need polish after a native-speaker review.

## QR scanner
`/scan` uses the browser's built-in `BarcodeDetector` (Chrome/Edge/Android, recent Safari). Where unsupported it says so and offers typing the HAKIO ID (and phone camera apps open the QR link directly).
The camera image never leaves the device. A web manifest is included; there is **no service worker/offline mode**, so "install to home screen" depends on the browser.
