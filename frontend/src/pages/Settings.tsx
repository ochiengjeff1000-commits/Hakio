import { useT, tr } from "../i18n";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Alert, Button, Card, CheckField, PageHeader, StatusBadge, TextField } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";
import { formatDate } from "../utils/validation";

interface RoleInfo { slug: string; name: string; description: string; scope: string; privileged: boolean; requestable: boolean; instant: boolean }
const msgOf = (x: unknown) => (x instanceof ApiError ? x.message : tr("We couldn't reach HAKIO. Try again."));

function Preferences() { const t = useT();
  const [p, setP] = useState<Record<string, boolean> | null>(null);
  useEffect(() => { api.get("/account/notification-preferences/").then(setP).catch(() => {}); }, []);
  if (!p) return null;
  const toggle = async (k: string, v: boolean) => setP(await api.patch("/account/notification-preferences/", { [k]: v }));
  return (
    <Card title={t("Email preferences")} description={t("Security and account emails are always sent.")}>
      <div className="space-y-3">
        <CheckField checked disabled label={t("Security alerts and account notices (required)")} onChange={() => {}} />
        <CheckField checked={p.organization_activity} onChange={(e) => toggle("organization_activity", e.target.checked)} label={t("Organization activity")} />
        <CheckField checked={p.marketplace_activity} onChange={(e) => toggle("marketplace_activity", e.target.checked)} label={t("Marketplace activity (when it launches)")} />
        <CheckField checked={p.product_updates} onChange={(e) => toggle("product_updates", e.target.checked)} label={t("Product news and updates")} />
      </div>
    </Card>
  );
}

function Roles() { const t = useT();
  const { reload } = useAuth();
  const [roles, setRoles] = useState<RoleInfo[]>([]);
  const [mine, setMine] = useState<string[]>([]);
  const [pending, setPending] = useState<Record<string, string>[]>([]);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const load = async () => {
    const [c, m, r] = await Promise.all([api.get<RoleInfo[]>("/access/roles/"), api.get<RoleInfo[]>("/access/my-roles/"), api.get<Record<string, string>[]>("/access/role-requests/")]);
    setRoles(c.filter((x) => x.requestable)); setMine(m.map((x) => x.slug)); setPending(r.filter((x) => x.status === "PENDING"));
  };
  useEffect(() => { load().catch(() => {}); }, []);
  const request = async (slug: string) => {
    try { const r = await api.post("/access/role-requests/", { role: slug }); setMsg({ kind: "success", text: r.status === "APPROVED" ? tr("Role added.") : tr("Request sent. A HAKIO reviewer will respond.") }); await load(); reload(); }
    catch (x) { setMsg({ kind: "error", text: msgOf(x) }); }
  };
  return (
    <Card title={t("Roles")} description={t("Some roles are instant. Industry roles are reviewed by HAKIO staff before they're granted.")}>
      {msg && <div className="mb-3"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <ul className="divide-y divide-line">{roles.map((r) => {
        const has = mine.includes(r.slug), isPending = pending.some((p) => p.role === r.slug);
        return (<li key={r.slug} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
          <div><p className="font-semibold text-navy-900">{r.name}</p><p className="text-xs text-muted">{r.description}</p></div>
          {has ? <StatusBadge status="ACTIVE" /> : isPending ? <StatusBadge status="PENDING" /> : <Button variant="secondary" onClick={() => request(r.slug)}>{r.instant ? tr("Add role") : tr("Request role")}</Button>}
        </li>);
      })}</ul>
    </Card>
  );
}

function Privacy() { const t = useT();
  const [consents, setConsents] = useState<{ document: string; version: string; accepted_at: string }[]>([]);
  const [reqs, setReqs] = useState<{ id: string; kind: string; status: string; created_at: string }[]>([]);
  const [msg, setMsg] = useState("");
  const load = () => { api.get("/account/consents/").then(setConsents).catch(() => {}); api.get("/account/privacy-requests/").then(setReqs).catch(() => {}); };
  useEffect(load, []);
  const send = async (kind: string) => { try { await api.post("/account/privacy-requests/", { kind }); setMsg(tr("Request received. We'll respond by email.")); load(); } catch (x) { setMsg(msgOf(x)); } };
  return (
    <Card title={t("Privacy")} description={t("You can ask HAKIO for a copy of your data, a correction, or deletion.")}>
      {msg && <div className="mb-3"><Alert kind="info">{msg}</Alert></div>}
      <div className="flex flex-wrap gap-2"><Button variant="secondary" onClick={() => send("EXPORT")}>{t("Request my data")}</Button><Button variant="secondary" onClick={() => send("CORRECTION")}>{t("Request a correction")}</Button><Button variant="secondary" onClick={() => send("DELETION")}>{t("Request deletion")}</Button></div>
      {reqs.length > 0 && <ul className="mt-4 divide-y divide-line text-sm">{reqs.map((r) => <li key={r.id} className="flex justify-between py-2"><span>{r.kind.toLowerCase()} · {formatDate(r.created_at)}</span><StatusBadge status={r.status} /></li>)}</ul>}
      <h3 className="mt-5 text-sm font-bold text-navy-900">{t("Terms you've accepted")}</h3>
      <ul className="mt-1 text-sm text-muted">{consents.map((c, i) => <li key={i}>{c.document.replace(/_/g, " ").toLowerCase()} {t("· version")} {c.version} · {formatDate(c.accepted_at)}</li>)}</ul>
    </Card>
  );
}

function Deactivate() { const t = useT();
  const { signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  async function go(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (!pw) return setErr(tr("Enter your password to confirm."));
    try { await api.post("/account/deactivate/", { password: pw }); await signOut(); window.location.assign("/login"); } catch (x) { setErr(msgOf(x)); }
  }
  return (
    <Card title={t("Deactivate account")} description={t("You'll be signed out everywhere. You can reactivate later using a code sent to your email.")}>
      {!open ? <Button variant="danger" onClick={() => setOpen(true)}>{t("Deactivate my account")}</Button> : (
        <form onSubmit={go} className="max-w-sm space-y-3" noValidate>{err && <Alert kind="error">{err}</Alert>}
          <TextField label={t("Password")} type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} />
          <div className="flex gap-2"><Button type="submit" variant="danger">{t("Confirm deactivation")}</Button><Button type="button" variant="secondary" onClick={() => setOpen(false)}>{t("Cancel")}</Button></div></form>)}
    </Card>
  );
}

export default function Settings() { const t = useT();
  return (<><PageHeader title={t("Account settings")}>{t("Email preferences, roles and privacy.")}</PageHeader><div className="space-y-4"><Preferences /><Roles /><Privacy /><Deactivate /></div></>);
}
