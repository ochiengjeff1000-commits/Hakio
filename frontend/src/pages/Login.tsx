import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AuthCard } from "../layouts/PublicLayout";
import { useT } from "../i18n";
import { Alert, Button, TextField } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";
import type { AuthPayload } from "../types";
import { errorText } from "../i18n/errors";

export default function Login() {
  const t = useT();
  const { signIn } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<{ kind: "error" | "warning"; text: string; action?: "recover" } | null>(null);
  const [busy, setBusy] = useState(false);
  const notice = (loc.state as { notice?: string } | null)?.notice;

  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(null);
    if (!identifier.trim() || !password) return setErr({ kind: "error", text: t("Enter your email or username and your password.") });
    setBusy(true);
    try {
      const data = await api.post<AuthPayload>("/auth/login/", { identifier: identifier.trim(), password }, false);
      signIn(data);
      nav((loc.state as { from?: string } | null)?.from ?? "/app", { replace: true });
    } catch (x) {
      if (!(x instanceof ApiError)) return setErr({ kind: "error", text: t("We couldn't reach HAKIO. Check your connection and try again.") });
      if (x.code === "email_not_verified") return nav("/verify-email", { state: { email: x.details.email, fromLogin: true } });
      if (x.code === "account_deactivated" && x.details.can_recover) return setErr({ kind: "warning", text: t("This account is deactivated."), action: "recover" });
      setErr({ kind: x.code === "login_locked" ? "warning" : "error", text: errorText(x.code, x.message, t) });
    } finally { setBusy(false); }
  }

  return (
    <AuthCard title={t("Sign in to HAKIO")} subtitle={t("Use your email address or username.")}>
      <form onSubmit={submit} noValidate className="space-y-4">
        {notice && <Alert kind="success">{notice}</Alert>}
        {err && <Alert kind={err.kind}>{err.text}{err.action === "recover" && <> <Link to="/recover" className="font-semibold underline">{t("Recover this account")}</Link></>}</Alert>}
        <TextField label={t("Email or username")} autoComplete="username" value={identifier} onChange={(e) => setIdentifier(e.target.value)} />
        <TextField label={t("Password")} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <div className="text-right text-sm"><Link to="/forgot-password" className="font-semibold text-hakio-blue-dark underline">{t("Forgot password?")}</Link></div>
        <Button type="submit" full loading={busy}>{t("Sign in")}</Button>
        <p className="text-center text-sm text-muted">{t("New to HAKIO?")} <Link className="font-semibold text-hakio-blue-dark underline" to="/register">{t("Create an account")}</Link></p>
      </form>
    </AuthCard>
  );
}
