# Email (cPanel SMTP) setup and testing

1. In cPanel > **Email Accounts** create `no-reply@YOURDOMAIN.com` with a strong password.
2. cPanel > that account > **Connect Devices** shows the host (usually `mail.YOURDOMAIN.com`) and ports.
3. Set in `backend/.env`:
```
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=mail.YOURDOMAIN.com
EMAIL_PORT=587            EMAIL_USE_TLS=True    EMAIL_USE_SSL=False     # STARTTLS
# or: EMAIL_PORT=465      EMAIL_USE_TLS=False   EMAIL_USE_SSL=True      # implicit TLS
EMAIL_HOST_USER=no-reply@YOURDOMAIN.com          # the FULL address
EMAIL_HOST_PASSWORD=...
DEFAULT_FROM_EMAIL=HAKIO <no-reply@YOURDOMAIN.com>
```
4. **Test** (inside the backend container or venv): `python manage.py send_test_email you@gmail.com`.
   It checks connection, encryption and login separately and prints which step failed, then sends a branded
   message. Do this before announcing launch. **Nothing here claims delivery works until you run it with real credentials.**
5. **Domain configuration** (DNS, in cPanel > Zone Editor / Email Deliverability): make sure SPF and DKIM show
   "valid" and add a DMARC record (`_dmarc` TXT, start with `v=DMARC1; p=none; rua=mailto:you@YOURDOMAIN.com`).
   Without these, Gmail/Outlook often send OTPs to spam. Send tests to Gmail, Outlook and Yahoo and check spam.
6. **Provider limits**: shared cPanel hosting usually caps outgoing mail per hour per domain (commonly 100–500;
   ask your host). Each sign-up uses 1 email (+1 per resend); every password reset, email change and security
   alert uses more. Watch the `email_delivery_records` table (admin) for FAILED rows. If you hit the limit, move
   to a transactional provider (SES, SendGrid, Postmark, Mailgun): add a class implementing
   `BaseEmailProvider.send()` in `apps/notifications/providers.py` and set `EMAIL_PROVIDER` to its dotted path.
   No authentication code changes.
7. Failure behaviour: if SMTP fails during sign-up the account is created pending, the user sees "we couldn't send
   the email" with a Resend button, the failure is recorded (error text only, never the code), and the undelivered
   code does not block an immediate retry.


## Stop seeing the OTP in the terminal (local development)
The terminal shows codes because `backend/.env` has `EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend`. To send real email, set in `backend/.env`:

```
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=mail.yourdomain.com        # cPanel > Email Accounts > Connect Devices
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=no-reply@yourdomain.com
EMAIL_HOST_PASSWORD=<that mailbox's password>
DEFAULT_FROM_EMAIL=HAKIO <no-reply@yourdomain.com>
```
Restart `runserver`, then check with `python manage.py send_test_email you@gmail.com`. A failed send is recorded in the admin under Email delivery records.
