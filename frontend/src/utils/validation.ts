import { tr, tt } from "../i18n";
export const emailOk = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.trim());
export const usernameError = (v: string): string | null => {
  if (!/^[A-Za-z][A-Za-z0-9_.]{2,29}$/.test(v)) return "Use 3–30 letters, numbers, dots or underscores, starting with a letter.";
  if (/\.\.|__/.test(v) || /[._]$/.test(v)) return tr("No repeated dots/underscores, and don't end with one.");
  return null;
};
export const phoneError = (v: string): string | null =>
  v && !/^\+?[0-9][0-9 ()\-]{6,19}$/.test(v.trim()) ? tr("Enter a valid phone number, e.g. +254 700 000 000.") : null;

export interface PasswordCheck { score: 0 | 1 | 2 | 3 | 4; label: string; rules: { ok: boolean; text: string }[] }
export function checkPassword(pw: string): PasswordCheck {
  const rules = [
    { ok: pw.length >= 10, text: tr("At least 10 characters") },
    { ok: /[a-z]/.test(pw) && /[A-Z]/.test(pw), text: tr("Upper and lower case letters") },
    { ok: /\d/.test(pw), text: "A number" },
    { ok: /[^A-Za-z0-9]/.test(pw) || pw.length >= 16, text: "A symbol, or 16+ characters" },
  ];
  const score = rules.filter((r) => r.ok).length as 0 | 1 | 2 | 3 | 4;
  return { score, label: [tr("Too short"), tr("Weak"), tr("Fair"), tr("Good"), tr("Strong")][score], rules };
}

export const formatDate = (iso: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));

export const SECURITY_EVENT_LABELS: Record<string, string> = {
  login_success: tt("Signed in"), login_failed: tt("Failed sign-in attempt"), login_blocked: tt("Blocked sign-in (account status)"),
  logout: tt("Signed out"), email_verified: tt("Email confirmed"), password_changed: tt("Password changed"), password_reset: tt("Password reset"),
  email_changed: tt("Email address changed"), session_revoked: tt("Device signed out"), other_sessions_revoked: tt("Other devices signed out"),
  account_status_changed: tt("Account status changed"), refresh_token_reuse_detected: tt("Suspicious session activity blocked"),
};
