import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AuthCard } from "../layouts/PublicLayout";
import { Alert, Button, OtpInput, PasswordMeter, TextField } from "../components/ui";
import { useCooldown } from "../hooks/useCooldown";
import { ApiError, api } from "../services/api";
import { checkPassword, emailOk } from "../utils/validation";
import { useT, tr } from "../i18n";

export function ForgotPassword() {
  const t = useT();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (!emailOk(email)) return setErr(t("Enter a valid email address."));
    setBusy(true);
    try {
      const r = await api.post("/auth/password-reset/request/", { email: email.trim() }, false);
      nav("/reset-password", { state: { email: email.trim().toLowerCase(), cooldown: r.cooldown_seconds } });
    } catch (x) { setErr(x instanceof ApiError ? x.message : tr("We couldn't reach HAKIO. Try again.")); } finally { setBusy(false); }
  }
  return (
    <AuthCard title={t("Forgot your password?")} subtitle={t("Enter your account email. If it matches an account, we'll send a 6-digit code.")}>
      <form onSubmit={submit} noValidate className="space-y-4">
        {err && <Alert kind="error">{err}</Alert>}
        <TextField label={t("Email address")} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <Button type="submit" full loading={busy}>{t("Send code")}</Button>
        <p className="text-center text-sm"><Link to="/login" className="font-semibold text-hakio-blue-dark underline">{t("Back to sign in")}</Link></p>
      </form>
    </AuthCard>
  );
}

export function ResetPassword() { const t = useT();
  const nav = useNavigate();
  const email = ((useLocation().state ?? {}) as { email?: string }).email ?? "";
  const cooldown = useCooldown(((useLocation().state ?? {}) as { cooldown?: number }).cooldown ?? 60);
  const [step, setStep] = useState<"code" | "password">("code");
  const [code, setCode] = useState("");
  const [token, setToken] = useState("");
  const [pw, setPw] = useState({ password: "", password_confirm: "" });
  const [err, setErr] = useState("");
  const [fields, setFields] = useState<Record<string, string>>({});
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);

  if (!email) return (
    <AuthCard title={t("Reset your password")}><Alert kind="info">{t("Start by entering your email.")}</Alert>
      <Link to="/forgot-password" className="mt-4 inline-block font-semibold text-hakio-blue-dark underline">{t("Request a code")}</Link></AuthCard>
  );

  async function verify(value: string) {
    if (value.length !== 6) return;
    setBusy(true); setErr("");
    try { const r = await api.post("/auth/password-reset/verify/", { email, code: value }, false); setToken(r.reset_token); setStep("password"); }
    catch (x) { setCode(""); setErr(x instanceof ApiError ? x.message : tr("We couldn't verify that code.")); } finally { setBusy(false); }
  }
  async function resend() {
    try { const r = await api.post("/auth/password-reset/request/", { email }, false); cooldown.start(r.cooldown_seconds); setCode(""); setInfo(tr("If the address matches an account, a new code is on its way.")); setErr(""); }
    catch (x) { setErr(x instanceof ApiError ? x.message : tr("Try again shortly.")); }
  }
  async function save(e: FormEvent) {
    e.preventDefault(); setErr(""); setFields({});
    const f: Record<string, string> = {};
    if (checkPassword(pw.password).score < 3 || pw.password.length < 10) f.password = tr("Use at least 10 characters with letters, numbers and a symbol.");
    if (pw.password !== pw.password_confirm) f.password_confirm = tr("Passwords don't match.");
    setFields(f); if (Object.keys(f).length) return;
    setBusy(true);
    try { await api.post("/auth/password-reset/confirm/", { reset_token: token, ...pw }, false); nav("/login", { state: { notice: tr("Password updated. Sign in with your new password.") } }); }
    catch (x) { if (x instanceof ApiError) { setFields(x.fieldErrors); if (x.code !== "validation_error") setErr(x.message); } else setErr(tr("We couldn't reach HAKIO.")); } finally { setBusy(false); }
  }

  return step === "code" ? (
    <AuthCard title={t("Enter your reset code")} subtitle={`If ${email} matches an account, we sent a 6-digit code. It expires in 10 minutes.`}>
      <div className="space-y-5">
        {info && <Alert kind="success">{info}</Alert>}{err && <Alert kind="error">{err}</Alert>}
        <OtpInput value={code} onChange={setCode} onComplete={verify} disabled={busy} error={!!err} />
        <Button full loading={busy} disabled={code.length !== 6} onClick={() => verify(code)}>{t("Continue")}</Button>
        <div className="text-sm">{cooldown.left > 0 ? <span className="text-muted">{t("Resend available in")} {cooldown.left}{t("s")}</span> : <button className="font-semibold text-hakio-blue-dark underline" onClick={resend}>{t("Resend code")}</button>}</div>
      </div>
    </AuthCard>
  ) : (
    <AuthCard title={t("Choose a new password")} subtitle={t("You'll be signed out of every device.")}>
      <form onSubmit={save} noValidate className="space-y-4">
        {err && <Alert kind="error">{err}</Alert>}
        <div><TextField label={t("New password")} type="password" autoComplete="new-password" value={pw.password} onChange={(e) => setPw({ ...pw, password: e.target.value })} error={fields.password} /><PasswordMeter value={pw.password} /></div>
        <TextField label={t("Confirm new password")} type="password" autoComplete="new-password" value={pw.password_confirm} onChange={(e) => setPw({ ...pw, password_confirm: e.target.value })} error={fields.password_confirm} />
        <Button type="submit" full loading={busy}>{t("Update password")}</Button>
      </form>
    </AuthCard>
  );
}
