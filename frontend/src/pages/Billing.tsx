import { useT, tr } from "../i18n";
import { useState } from "react";
import { Alert, Button, Card, EmptyState, PageHeader, SelectField, Spinner, StatusBadge, TextField } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { errMsg, useFetch } from "../hooks/useFetch";
import { api, request } from "../services/api";
import type { PaymentT, Plan } from "../types";
import { formatDate } from "../utils/validation";

interface Providers { providers: { code: string; label: string; currencies: string[]; needs_phone: boolean }[]; configured: boolean; message: string }
interface Sub { id: string; plan: Plan; status: string; current_period_end: string | null }

export default function Billing() { const t = useT();
  const { user } = useAuth();
  const orgs = (user?.organizations ?? []).filter((o) => o.permissions.includes("org.billing.manage"));
  const [orgId, setOrgId] = useState(orgs[0]?.id ?? "");
  const providers = useFetch<Providers>("/payments/providers/");
  const plans = useFetch<Plan[]>("/payments/plans/");
  const subs = useFetch<Sub[]>(orgId ? `/payments/subscriptions/?organization=${orgId}` : null, [orgId]);
  const pays = useFetch<PaymentT[]>("/payments/");
  const [provider, setProvider] = useState("");
  const [phone, setPhone] = useState("");
  const [msg, setMsg] = useState<{ kind: "success" | "error" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState("");
  const prov = providers.data?.providers.find((p) => p.code === (provider || providers.data?.providers[0]?.code));
  const active = subs.data?.find((s) => s.status === "ACTIVE");

  async function subscribe(plan: Plan) {
    if (!prov) return;
    setMsg(null); setBusy(String(plan.id));
    try {
      const key = crypto.randomUUID();
      const r = await fetchWithKey(plan.id, key);
      if (r.redirect_url) { window.location.assign(r.redirect_url); return; }
      setMsg({ kind: "info", text: r.message || tr("Payment started. This page updates once the provider confirms.") });
      pays.reload(); subs.reload();
    } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } finally { setBusy(""); }
  }
  async function fetchWithKey(planId: number, key: string) {
    return request("/payments/subscriptions/", { method: "POST", body: { organization_id: orgId, plan_id: planId, provider: prov!.code, phone, return_url: window.location.origin }, headers: { "Idempotency-Key": key } });
  }
  const refund = async (p: PaymentT) => { const reason = window.prompt(tr("Why are you asking for a refund?")); if (!reason) return; try { await api.post(`/payments/${p.id}/refund/`, { reason }); setMsg({ kind: "success", text: tr("Refund requested. HAKIO staff will review it.") }); pays.reload(); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };

  return (
    <>
      <PageHeader title={t("Billing")}>{t("Business plans and payment history. Marketplace sales are paid directly between buyer and seller.")}</PageHeader>
      <div className="space-y-4">
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
        {providers.data && !providers.data.configured && <Alert kind="warning" title={t("Payments aren't switched on yet")}>{providers.data.message} {t("The server operator needs to add M-Pesa and/or card provider credentials. Nothing here will take money until they do.")}</Alert>}
        {orgs.length === 0 ? <EmptyState title={t("No billing access")}>{t("Plans are bought by organization owners and administrators. Individuals don't need a plan.")}</EmptyState> : (
          <Card title={t("Subscription")} description={t("Plans raise how many products your organization can register.")}>
            {orgs.length > 1 && <SelectField label={t("Organization")} value={orgId} onChange={(e) => setOrgId(e.target.value)} options={orgs.map((o) => ({ value: o.id, label: o.name }))} />}
            {subs.loading ? <Spinner /> : active ? <p className="mt-2 text-sm">{t("Active:")} <b>{active.plan.name}</b>{active.current_period_end && ` until ${formatDate(active.current_period_end)}`}</p> : <p className="mt-2 text-sm text-muted">{t("No active plan. Free limit applies.")}</p>}
            {!active && providers.data?.configured && (
              <div className="mt-4 space-y-3">
                <SelectField label={t("Pay with")} value={prov?.code ?? ""} onChange={(e) => setProvider(e.target.value)} options={providers.data.providers.map((p) => ({ value: p.code, label: `${p.label} (${p.currencies.join(", ")})` }))} />
                {prov?.needs_phone && <TextField label={t("M-Pesa phone number")} type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} hint={t("You'll get a prompt on this phone to enter your PIN.")} />}
                {plans.data?.length === 0 && <p className="text-sm text-muted">{t("No plans have been published yet.")}</p>}
                <ul className="space-y-2">{plans.data?.filter((p) => prov?.currencies.includes(p.currency)).map((p) => <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line p-3 text-sm"><span><b className="text-navy-900">{p.name}</b> · {p.currency} {p.amount}/{p.interval.toLowerCase()} · {p.max_org_products || "unlimited"} {t("products")}<br /><span className="text-xs text-muted">{p.description}</span></span><Button loading={busy === String(p.id)} onClick={() => subscribe(p)}>{t("Subscribe")}</Button></li>)}</ul>
              </div>)}
          </Card>)}
        <Card title={t("Payments")}>{pays.loading ? <Spinner /> : !pays.data?.length ? <p className="text-sm text-muted">{t("No payments yet.")}</p> : (
          <ul className="divide-y divide-line">{pays.data.map((p) => <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"><span>{p.currency} {p.amount} · {p.provider} · {formatDate(p.created_at)}{p.receipt && <span className="block font-mono text-xs text-muted">{p.receipt}</span>}{p.failure_reason && <span className="block text-xs text-danger">{p.failure_reason}</span>}</span>
            <span className="flex items-center gap-2"><StatusBadge status={p.status === "SUCCEEDED" ? "VERIFIED" : p.status === "FAILED" ? "REJECTED" : p.status === "REFUNDED" ? "EXPIRED" : "PENDING"} />{p.status === "SUCCEEDED" && !p.refunds.length && <button className="text-xs underline" onClick={() => refund(p)}>{t("Request refund")}</button>}</span></li>)}</ul>)}</Card>
      </div>
    </>
  );
}
