import { useT, tr } from "../i18n";
import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Alert, Button, Card, EmptyState, OtpInput, PageHeader, PasswordMeter, TextField } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";
import type { Me, Session } from "../types";
import { SECURITY_EVENT_LABELS, checkPassword, emailOk, formatDate } from "../utils/validation";

type Msg = { kind: "success" | "error"; text: string } | null;
const errText = (x: unknown) => (x instanceof ApiError ? x.message : tr("We couldn't reach HAKIO. Try again."));

function PasswordCard() { const t = useT();
  const [f, setF] = useState({ current_password: "", password: "", password_confirm: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault(); setMsg(null);
    const v: Record<string, string> = {};
    if (!f.current_password) v.current_password = tr("Enter your current password.");
    if (f.password.length < 10 || checkPassword(f.password).score < 3) v.password = tr("Use at least 10 characters with letters, numbers and a symbol.");
    if (f.password !== f.password_confirm) v.password_confirm = tr("Passwords don't match.");
    setErrors(v); if (Object.keys(v).length) return;
    setBusy(true);
    try { await api.post("/account/password/change/", f); setF({ current_password: "", password: "", password_confirm: "" }); setMsg({ kind: "success", text: tr("Password updated. Other devices were signed out.") }); }
    catch (x) { if (x instanceof ApiError) setErrors(x.fieldErrors); setMsg({ kind: "error", text: x instanceof ApiError && x.code === "validation_error" ? tr("Please correct the highlighted fields.") : errText(x) }); } finally { setBusy(false); }
  }
  return (
    <Card title={t("Change password")} description={t("Changing it signs out your other devices.")}>
      <form onSubmit={submit} noValidate className="space-y-4">
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
        <TextField label={t("Current password")} type="password" autoComplete="current-password" value={f.current_password} onChange={(e) => setF({ ...f, current_password: e.target.value })} error={errors.current_password} />
        <div className="grid gap-4 sm:grid-cols-2">
          <div><TextField label={t("New password")} type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} error={errors.password} /><PasswordMeter value={f.password} /></div>
          <TextField label={t("Confirm new password")} type="password" autoComplete="new-password" value={f.password_confirm} onChange={(e) => setF({ ...f, password_confirm: e.target.value })} error={errors.password_confirm} />
        </div>
        <Button type="submit" loading={busy}>{t("Update password")}</Button>
      </form>
    </Card>
  );
}

function EmailCard({ user }: { user: Me }) { const t = useT();
  const { setUser } = useAuth();
  const [step, setStep] = useState<"form" | "code">("form");
  const [f, setF] = useState({ new_email: "", password: "" });
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  async function request(e: FormEvent) {
    e.preventDefault(); setMsg(null);
    if (!emailOk(f.new_email)) return setMsg({ kind: "error", text: tr("Enter a valid new email address.") });
    if (!f.password) return setMsg({ kind: "error", text: tr("Enter your password to confirm it's you.") });
    setBusy(true);
    try { await api.post("/account/email-change/", f); setStep("code"); } catch (x) { setMsg({ kind: "error", text: errText(x) }); } finally { setBusy(false); }
  }
  async function confirm(value: string) {
    if (value.length !== 6) return; setBusy(true); setMsg(null);
    try { setUser(await api.post<Me>("/account/email-change/confirm/", { new_email: f.new_email, code: value })); setStep("form"); setF({ new_email: "", password: "" }); setMsg({ kind: "success", text: tr("Email updated and confirmed.") }); }
    catch (x) { setCode(""); setMsg({ kind: "error", text: errText(x) }); } finally { setBusy(false); }
  }
  return (
    <Card title={t("Email address")} description={`Currently ${user.email}. A new address must be confirmed with a code before it replaces this one.`}>
      {msg && <div className="mb-4"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      {step === "form" ? (
        <form onSubmit={request} noValidate className="space-y-4">
          <TextField label={t("New email address")} type="email" value={f.new_email} onChange={(e) => setF({ ...f, new_email: e.target.value })} />
          <TextField label={t("Your password")} type="password" autoComplete="current-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
          <Button type="submit" loading={busy}>{t("Send confirmation code")}</Button>
        </form>
      ) : (
        <div className="space-y-4"><p className="text-sm text-muted">{t("If")} {f.new_email} {t("can be used, we sent it a 6-digit code.")}</p>
          <OtpInput value={code} onChange={setCode} onComplete={confirm} disabled={busy} /><button className="text-sm text-muted underline" onClick={() => setStep("form")}>{t("Use a different address")}</button></div>
      )}
    </Card>
  );
}

function SessionsCard() { const t = useT();
  const [rows, setRows] = useState<Session[] | null>(null);
  const [err, setErr] = useState(false);
  const load = useCallback(() => api.get<Session[]>("/auth/sessions/").then(setRows).catch(() => setErr(true)), []);
  useEffect(() => { load(); }, [load]);
  return (
    <Card title={t("Signed-in devices")} description={t("Sign out anything you don't recognise.")} action={rows && rows.length > 1 ? <Button variant="secondary" onClick={async () => { await api.post("/auth/sessions/revoke-others/"); load(); }}>{t("Sign out other devices")}</Button> : undefined}>
      {err ? <Alert kind="error">{t("Couldn't load devices.")}</Alert> : !rows ? null : (
        <ul className="divide-y divide-line">{rows.map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-3 py-3 text-sm">
            <div><p className="font-semibold text-navy-900">{s.device || tr("Unknown device")}{s.current && <span className="ml-2 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-800">{t("This device")}</span>}</p><p className="text-xs text-muted">{s.ip ?? tr("Unknown IP")} {t("· last active")} {formatDate(s.last_used_at)}</p></div>
            {!s.current && <Button variant="ghost" onClick={async () => { await api.del(`/auth/sessions/${s.id}/`); load(); }}>{t("Sign out")}</Button>}
          </li>))}</ul>)}
    </Card>
  );
}

function ActivityCard() { const t = useT();
  const [rows, setRows] = useState<{ id: string; type: string; ip: string | null; created_at: string }[] | null>(null);
  useEffect(() => { api.get("/account/security-activity/").then(setRows).catch(() => setRows([])); }, []);
  return (
    <Card title={t("Recent security activity")}>
      {!rows ? null : rows.length === 0 ? <EmptyState title={t("No activity yet")} /> : (
        <ul className="divide-y divide-line">{rows.map((e) => <li key={e.id} className="flex items-center justify-between gap-3 py-2.5 text-sm"><span className="font-semibold text-navy-900">{SECURITY_EVENT_LABELS[e.type] ? t(SECURITY_EVENT_LABELS[e.type]) : e.type.replace(/_/g, " ")}</span><span className="text-xs text-muted">{e.ip ?? ""} · {formatDate(e.created_at)}</span></li>)}</ul>)}
    </Card>
  );
}

export default function Security() { const t = useT();
  const { user } = useAuth();
  if (!user) return null;
  return (<><PageHeader title={t("Security")}>{t("Protect your account and review where it's signed in.")}</PageHeader><div className="space-y-4"><PasswordCard /><EmailCard user={user} /><SessionsCard /><ActivityCard /></div></>);
}
