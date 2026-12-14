# Payments, M-Pesa, Stripe and what HAKIO does (and doesn't) do with money

## Principles built into the code
* **HAKIO never holds marketplace funds by default.** Buyers pay sellers directly (M-Pesa send-money, bank, cash). HAKIO records the
  seller's "payment received" and "handed over" and the buyer's "I received the device", and only then moves ownership.
  `MARKETPLACE_ONPLATFORM_PAYMENTS=False` (default) makes every order `DIRECT`, and `POST /payments/orders/<id>/pay/` answers 403.
* **A payment confirmation never proves handover.** Even with on-platform payments on, a verified callback only moves an order to
  PAYMENT_CONFIRMED. Ownership still needs seller handover + buyer receipt.
* **On-platform marketplace payments are off by default.** Before enabling them you need the appropriate licensed payment arrangement or partner,
  and a refund/chargeback policy. IntaSend collects the buyer's STK payment into its wallet, then a separate MPESA-B2C payout sends the order amount
  to the seller's private payout number after the collection becomes available. Seller payouts happen before handover in this flow; keep that timing
  in mind when defining dispute and refund policy.
* **Money-taking features you can use today (with credentials):** organization subscriptions paid to *your own* M-Pesa shortcode or
  Stripe account for *your own* services.
* **Nothing is simulated.** If no provider is configured, `/payments/providers/` says so, the Billing page says so, and subscribing
  returns 503 `provider_not_configured`. A payment becomes SUCCEEDED only from an authenticated provider confirmation with a matching amount.
  (`tests/fake_provider.py` is a test-only provider enabled solely by `config/settings_test.py`.)
* **HAKIO ships no prices.** Staff create plans (Staff console > Payments & plans, or `POST /payments/plans/`).

## IntaSend marketplace collection and seller payout
The listing form has a private M-Pesa payout number. It is stored on the seller's listing and is omitted from public listing responses. The buyer's
M-Pesa phone is used for an IntaSend STK Push collection. HAKIO waits for IntaSend to confirm the amount and for the wallet clearing status to become
`AVAILABLE`, then requests an automatic `MPESA-B2C` payout to the number saved on that listing. Payouts are reconciled by `python manage.py process_orders`;
the seller can see whether their payout is processing, paid or failed on the order.

To configure it, set `INTASEND_SECRET_KEY` to a server-side secret and set `INTASEND_AUTO_PAYOUTS=True`. Also set
`MARKETPLACE_ONPLATFORM_PAYMENTS=True`. Start with IntaSend's `_test_` key and test payout number. The account's KES wallet must support disbursements
(`can_disburse`), and IntaSend requires at least KES 10 per MPESA-B2C payout. Automatic payouts use `requires_approval: NO`; they debit the IntaSend
wallet, including provider charges. Top up and reconcile that wallet. The secret key must never be placed in frontend code or committed. Use a fresh
rotated key; keys pasted into chat are exposed.

This flow is not yet verified against IntaSend's live service. Test collection, clearing, payout success, payout failure, insufficient balance, and
reconciliation with sandbox keys before enabling live transactions.

## M-Pesa (Safaricom Daraja STK Push), what you must do
1. Register at developer.safaricom.co.ke, create an app, get **Consumer Key/Secret**; test in the **sandbox** (shortcode 174379 and the
   public sandbox passkey on the portal).
2. For production: a Paybill or Till (Buy Goods) shortcode, a **Lipa na M-Pesa Online passkey** from Safaricom (go-live request), and
   your server's callback URL whitelisted where Safaricom requires it.
3. Set `MPESA_ENV`, `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY`, `MPESA_TRANSACTION_TYPE`
   (`CustomerPayBillOnline` for Paybill, `CustomerBuyGoodsOnline` for Till), `PUBLIC_API_URL` (your public https origin) and a long random
   `MPESA_CALLBACK_SECRET`. HAKIO tells Safaricom to call
   `PUBLIC_API_URL/api/v1/payments/callbacks/mpesa/<MPESA_CALLBACK_SECRET>/` (Safaricom doesn't sign callbacks, so the path is the secret).
4. How a payment is handled: STK push -> customer enters PIN -> callback -> HAKIO **asks Safaricom (STK Query) to confirm** before
   crediting (`MPESA_VERIFY_CALLBACKS=True`), checks the amount, then activates the subscription. Duplicate callbacks are ignored (event key).
   Lost callbacks are caught by `python manage.py reconcile_payments` (cron every 5 minutes).
5. Only KES, whole shillings (amounts are rounded up). Phone numbers aren't stored: only the last 4 digits.
6. **Refunds:** M-Pesa reversals need the Reversal API with a security credential and Safaricom approval. HAKIO doesn't call it:
   staff approve the refund request in the Staff console, reverse it in the Safaricom portal, then record the real **reference** (HAKIO refuses to mark a
   refund done without one).
7. **Not tested against Safaricom:** the request/response handling is unit-tested with mocked HTTP and exact payload assertions. You must run
   a sandbox payment end to end before going live.

## Stripe (cards), what you must do
Create a Stripe account, set `STRIPE_SECRET_KEY`, add a webhook endpoint `PUBLIC_API_URL/api/v1/payments/webhooks/stripe/` for
`checkout.session.completed`, `checkout.session.async_payment_succeeded/failed` and `checkout.session.expired`, and set `STRIPE_WEBHOOK_SECRET`.
Webhook signatures (HMAC-SHA256 with a 5-minute replay window) are verified by HAKIO. Automatic refunds use Stripe's API when approved by staff.
Not tested against Stripe's live API (mocked HTTP; the signature algorithm is tested with real HMACs). Run a test-mode payment first.

## Adding another provider (Flutterwave, Paystack, PayPal...)
Subclass `BaseProvider` in `apps/payments/providers.py` (`is_configured`, `initiate`, `parse_webhook`, optional `verify`/`refund`), add its
dotted path to `PAYMENT_PROVIDER_CLASSES`, add a webhook route that calls `apply_provider_event`. Idempotency, amount checks, event logs and
fulfilment are shared.

## Operations
Cron: `*/5 * * * * docker compose exec -T backend python manage.py reconcile_payments`. Monitor `payments` with status PENDING for
more than an hour (the command marks those FAILED/timed_out), `payment_events`, and refunds in REQUESTED/APPROVED. Keep M-Pesa/Stripe
statements and reconcile them to the `payments` table monthly (that's an accounting task HAKIO can't do for you).
