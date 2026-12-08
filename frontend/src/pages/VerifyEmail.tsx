import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { AuthCard } from "../layouts/PublicLayout";
import { Alert, Button, OtpInput } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useCooldown } from "../hooks/useCooldown";
import { useMeta } from "../hooks/useMeta";
import { ApiError, api } from "../services/api";
import type { AuthPayload } from "../types";
import { useT } from "../i18n";

type View = "waiting" | "incorrect" | "expired" | "locked" | "delivery_failed" | "sent_again" | "success";

export default function VerifyEmail() {
  const t = useT();
  const loc = useLocation();
  const [params] = useSearchParams();
  const state = (loc.state ?? {}) as { email?: string; cooldown?: number; deliveryFailed?: boolean; fromLogin?: boolean };
  const email = state.email ?? params.get("email") ?? "";
  const { user, signIn } = useAuth();
  const nav = useNavigate();
  const { meta } = useMeta();
  const cooldown = useCooldown(state.deliveryFailed ? 0 : state.cooldown ?? (state.fromLogin ? 0 : meta.otp.resend_cooldown_seconds));
  const [code, setCode] = useState("");
  const [view, setView] = useState<View>(state.deliveryFailed ? "delivery_failed" : "waiting");
  const [busy, setBusy] = useState(false);
  const [resending, setResending] = useState(false);

  useEffect(() => { if (view === "success") { const t = setTimeout(() => nav("/app", { replace: true }), 900); return () => clearTimeout(t); } }, [view, nav]);

  if (user?.email_verified && view !== "success") {
    return (
      <AuthCard title={t("Email already verified")}>
        <Alert kind="success">{t("Your email address is already confirmed.")}</Alert>
        <Link to="/app" className="mt-4 inline-block font-semibold text-hakio-blue-dark underline">{t("Go to your dashboard")}</Link>
      </AuthCard>
    );
  }
  if (!email) {
    return (
      <AuthCard title={t("Confirm your email")}>
        <Alert kind="info">{t("Start from sign-up or sign-in so we know which address to confirm.")}</Alert>
        <div className="mt-4 flex gap-4 text-sm font-semibold text-hakio-blue-dark"><Link className="underline" to="/register">{t("Create account")}</Link><Link className="underline" to="/login">{t("Sign in")}</Link></div>
      </AuthCard>
    );
  }

  async function verify(value: string) {
    if (value.length !== 6 || busy) return;
    setBusy(true);
    try {
      const data = await api.post<AuthPayload>("/auth/verify-email/", { email, code: value }, false);
      signIn(data); setView("success");
    } catch (x) {
      setCode("");
      if (x instanceof ApiError) {
        if (x.code === "code_expired") setView("expired");
        else if (x.code === "too_many_attempts") setView("locked");
        else if (x.code === "rate_limited") setView("locked");
        else setView("incorrect");
      } else setView("incorrect");
    } finally { setBusy(false); }
  }

  async function resend() {
    setResending(true);
    try {
      const r = await api.post<{ cooldown_seconds: number }>("/auth/resend-otp/", { email }, false);
      cooldown.start(r.cooldown_seconds); setCode(""); setView("sent_again");
    } catch (x) {
      if (x instanceof ApiError && x.code === "email_delivery_failed") setView("delivery_failed");
      else if (x instanceof ApiError && x.code === "rate_limited") { cooldown.start(Number(x.details.retry_after) || 60); setView("locked"); }
      else setView("incorrect");
    } finally { setResending(false); }
  }

  const banner: Record<View, { kind: "info" | "error" | "success" | "warning"; text: string } | null> = {
    waiting: null,
    incorrect: { kind: "error", text: t("That code isn't correct. Check the email and try again.") },
    expired: { kind: "warning", text: t("This code has expired. Request a new one.") },
    locked: { kind: "error", text: t("Too many incorrect attempts. Request a new code.") },
    delivery_failed: { kind: "error", text: t("We couldn't send the email. Wait a moment and choose Resend code. If it keeps failing, contact HAKIO support.") },
    sent_again: { kind: "success", text: t("We sent a new code. Older codes no longer work.") },
    success: { kind: "success", text: t("Email confirmed. Taking you to your dashboard…") },
  };
  const b = banner[view];

  return (
    <AuthCard title={t("Confirm your email")} subtitle={view === "delivery_failed" ? t("We couldn't email {email} yet.", { email }) : t("Enter the 6-digit code we sent to {email}. It expires in {minutes} minutes.", { email, minutes: meta.otp.ttl_minutes })}>
      <div className="space-y-5">
        {b && <Alert kind={b.kind}>{b.text}</Alert>}
        <OtpInput value={code} onChange={setCode} onComplete={verify} disabled={busy || view === "success" || view === "locked" || view === "delivery_failed"} error={view === "incorrect"} />
        <Button full loading={busy} disabled={code.length !== 6 || view === "success"} onClick={() => verify(code)}>{t("Confirm email")}</Button>
        <div className="flex items-center justify-between text-sm">
          {cooldown.left > 0
            ? <span className="text-muted" aria-live="polite">{t("Resend available in {s}s", { s: cooldown.left })}</span>
            : <button type="button" onClick={resend} disabled={resending} className="font-semibold text-hakio-blue-dark underline disabled:opacity-60">{resending ? t("Sending…") : t("Resend code")}</button>}
          <Link to="/register" className="text-muted underline">{t("Use a different email")}</Link>
        </div>
      </div>
    </AuthCard>
  );
}
