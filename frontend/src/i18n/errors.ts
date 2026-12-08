import { tt } from "./index";

// Server error codes -> translatable messages. Unknown codes fall back to the server's own (English) message.
const MESSAGES: Record<string, string> = {
  invalid_credentials: tt("Incorrect email/username or password."),
  login_locked: tt("Too many failed sign-in attempts. Try again in 15 minutes or reset your password."),
  rate_limited: tt("Too many requests. Please wait a moment and try again."),
  invalid_code: tt("That code isn't correct. Check the email and try again."),
  code_expired: tt("This code has expired. Request a new one."),
  too_many_attempts: tt("Too many incorrect attempts. Request a new code."),
  email_delivery_failed: tt("We couldn't send the email. Try again in a moment."),
  account_suspended: tt("This account is suspended. Contact HAKIO support."),
  not_eligible: tt("This product can't be listed right now."),
  identifier_conflict: tt("This device is already registered. We've opened a review so you can show your claim."),
  ai_not_configured: tt("AI features aren't switched on for this server."),
  ai_unavailable: tt("The AI service couldn't answer right now. Please try again, or continue without it."),
};
export const errorText = (code: string, fallback: string, t: (k: string) => string) => (MESSAGES[code] ? t(MESSAGES[code]) : fallback);
