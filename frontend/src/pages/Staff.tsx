import { useT, tr, tt } from "../i18n";
import { useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Alert, Button, Card, EmptyState, PageHeader, SelectField, Spinner, TextField, cx } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { errMsg, useFetch } from "../hooks/useFetch";
import { api } from "../services/api";
import { StatusGrid } from "../components/Statuses";
import type { ProductDetail } from "../types";
import { useAIStatus } from "../components/AIBits";

/** AI aid for reviewers: summarises and points out gaps. It never decides, and the reviewer must still write the reason. */
function CaseAid({ kind, id }: { kind: "report" | "conflict" | "flag"; id: string }) { const t = useT();
  const ai = useAIStatus();
  const [out, setOut] = useState<{ summary: string; inconsistencies: string[]; questions: string[]; draft_note: string; note: string } | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (!ai?.features?.case_summary) return null;
  const go = async () => { setBusy(true); setErr(""); try { setOut(await api.post("/ai/staff/case-summary/", { kind, id })); } catch (x) { setErr(errMsg(x)); } finally { setBusy(false); } };
  return (
    <div className="mt-3 rounded-lg border border-line bg-navy-50 p-3">
      {!out ? <Button type="button" variant="secondary" loading={busy} onClick={go}>{t("AI summary")}</Button> : (
        <div className="space-y-2 text-sm"><p>{out.summary}</p>
          {out.inconsistencies.length > 0 && <div><p className="font-semibold text-navy-900">{t("Possible gaps or inconsistencies")}</p><ul className="list-disc pl-5">{out.inconsistencies.map((x) => <li key={x}>{x}</li>)}</ul></div>}
          {out.questions.length > 0 && <div><p className="font-semibold text-navy-900">{t("Questions worth asking")}</p><ul className="list-disc pl-5">{out.questions.map((x) => <li key={x}>{x}</li>)}</ul></div>}
          <p className="text-xs"><b>{t("Draft note (edit before use):")}</b> {out.draft_note}</p><p className="text-xs text-muted">{out.note}</p></div>)}
      {err && <p className="mt-2 text-sm text-danger">{err}</p>}
    </div>
  );
}

function EvidenceAid({ id }: { id: string }) { const t = useT();
  const ai = useAIStatus();
  const [out, setOut] = useState<{ identifier_match: string; matched: string[]; extracted: Record<string, string | null>; note: string } | null>(null);
  const [err, setErr] = useState("");
  if (!ai?.evidence_processing) return null;
  const go = async () => { setErr(""); try { setOut(await api.post("/ai/staff/evidence-check/", { evidence_id: id })); } catch (x) { setErr(errMsg(x)); } };
  return (
    <div className="mt-3 rounded-lg border border-line bg-navy-50 p-3 text-sm">
      {!out ? <Button type="button" variant="secondary" onClick={go}>{t("Read receipt with AI")}</Button> : (
        <div className="space-y-1"><p className="font-semibold text-navy-900">{t("Identifier on document vs registered:")} {out.identifier_match.replace("_", " ").toLowerCase()}</p>
          <p className="text-xs">{Object.entries(out.extracted).filter(([, v]) => v).map(([k, v]) => `${k.replace("_", " ")}: ${v}`).join(" · ")}</p><p className="text-xs text-muted">{out.note}</p></div>)}
      {err && <p className="mt-2 text-sm text-danger">{err}</p>}
    </div>
  );
}

type Decision = { value: string; label: string; needsNote?: boolean; extra?: { key: string; label: string } };

/** One reviewable item: shows details, lets a reviewer pick a decision, requires a written reason, and calls the real endpoint. */
function Review({ children, decisions, onSubmit }: { children: ReactNode; decisions: Decision[]; onSubmit: (d: string, note: string, extra: string) => Promise<void> }) { const t = useT();
  const [d, setD] = useState(decisions[0].value);
  const [note, setNote] = useState("");
  const [extra, setExtra] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const cur = decisions.find((x) => x.value === d)!;
  const go = async (e: FormEvent) => { e.preventDefault(); setErr(""); setBusy(true); try { await onSubmit(d, note, extra); setNote(""); } catch (x) { setErr(errMsg(x)); } finally { setBusy(false); } };
  return (
    <li className="rounded-xl border border-line bg-white p-4 text-sm">
      {children}
      <form onSubmit={go} className="mt-3 grid gap-2 sm:grid-cols-[180px_1fr_auto] sm:items-end">
        <SelectField label={t("Decision")} value={d} onChange={(e) => setD(e.target.value)} options={decisions.map((x) => ({ value: x.value, label: x.label }))} />
        <div className="space-y-2">{cur.extra && <TextField label={cur.extra.label} value={extra} onChange={(e) => setExtra(e.target.value)} />}<TextField label={t("Written reason (kept in the audit log)")} value={note} onChange={(e) => setNote(e.target.value)} /></div>
        <Button type="submit" loading={busy}>{t("Submit")}</Button>
      </form>
      {err && <div className="mt-2"><Alert kind="error">{err}</Alert></div>}
    </li>
  );
}

function Queue<T extends { id: string }>({ title, path, render, decisions, act, pick, empty }: { title: string; path: string; render: (t: T) => ReactNode; decisions: Decision[]; act: (t: T, d: string, note: string, extra: string) => Promise<unknown>; pick?: (r: unknown) => T[]; empty: string }) {
  const { data, loading, error, reload } = useFetch<unknown>(path);
  const rows = data ? (pick ? pick(data) : (data as T[])) : [];
  return (
    <Card title={title}>
      {loading ? <Spinner /> : error ? <Alert kind="error">{error.message}</Alert> : rows.length === 0 ? <EmptyState title={empty} /> : (
        <ul className="space-y-3">{rows.map((t) => <Review key={t.id} decisions={decisions} onSubmit={async (d, n, e) => { await act(t, d, n, e); reload(); }}>{render(t)}</Review>)}</ul>)}
    </Card>
  );
}

const P = (...x: [string, ReactNode][]) => <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-2">{x.map(([k, v]) => <div key={k}><dt className="text-xs text-muted">{k}</dt><dd className="font-semibold text-navy-900">{v ?? "—"}</dd></div>)}</dl>;
const post = (url: string, body: object) => api.post(url, body);

function ProductTools() { const t = useT();
  const [q, setQ] = useState("");
  const [p, setP] = useState<(ProductDetail & { staff: { open_conflicts: number; open_reports: number; open_cases: number } }) | null>(null);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [f, setF] = useState({ note: "", method: "", assessment: "AUTHENTIC", amethod: "PHYSICAL_INSPECTION" });
  const find = async (e: FormEvent) => { e.preventDefault(); setMsg(null); setP(null); try { setP(await api.get(`/staff/products/lookup/?q=${encodeURIComponent(q)}`)); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  const run = (url: string, body: object, ok: string) => async () => { setMsg(null); try { await post(url, body); setMsg({ kind: "success", text: ok }); setP(await api.get(`/staff/products/lookup/?q=${p!.hakio_id}`)); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  return (
    <Card title={t("Look up a product")} description={t("Search by HAKIO ID or exact serial/IMEI. Lookups are audit-logged.")}>
      <form onSubmit={find} className="flex items-end gap-2"><div className="flex-1"><TextField label={t("HAKIO ID, serial or IMEI")} value={q} onChange={(e) => setQ(e.target.value)} /></div><Button type="submit">{t("Find")}</Button></form>
      {msg && <div className="mt-3"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      {p && <div className="mt-4 space-y-3">
        {P([tr("Product"), `${p.brand} ${p.model}`], ["HAKIO ID", p.hakio_id], [tr("Identifiers"), p.identifiers.map((i) => `${i.kind} ${i.value}`).join(" · ")], [tr("Held by"), p.ownership?.label], [tr("Open conflicts / reports / cases"), `${p.staff.open_conflicts} / ${p.staff.open_reports} / ${p.staff.open_cases}`])}
        <StatusGrid s={p.statuses} />
        <div className="grid gap-2 sm:grid-cols-2"><TextField label={t("Note (required)")} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /><TextField label={t("Identity method (e.g. receipt matched serial)")} value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })} /></div>
        <div className="flex flex-wrap gap-2"><Button onClick={run(`/staff/products/${p.hakio_id}/identity/`, { decision: "verify", method: f.method, note: f.note }, tr("Identity verified."))}>{t("Verify identity")}</Button><Button variant="danger" onClick={run(`/staff/products/${p.hakio_id}/identity/`, { decision: "reject", note: f.note }, tr("Identity rejected."))}>{t("Reject identity")}</Button><Button variant="secondary" onClick={run(`/staff/products/${p.hakio_id}/ownership/`, { note: f.note }, tr("Ownership verified."))}>{t("Verify ownership")}</Button></div>
        <div className="grid gap-2 border-t border-line pt-3 sm:grid-cols-3"><SelectField label={t("Authenticity")} value={f.assessment} onChange={(e) => setF({ ...f, assessment: e.target.value })} options={["AUTHENTIC", "COUNTERFEIT", "INCONCLUSIVE"].map((v) => ({ value: v, label: v.toLowerCase() }))} /><SelectField label={t("Method")} value={f.amethod} onChange={(e) => setF({ ...f, amethod: e.target.value })} options={[{ value: "PHYSICAL_INSPECTION", label: tr("Physical inspection") }, { value: "PARTNER_ATTESTATION", label: tr("Partner attestation") }]} /><div className="flex items-end"><Button variant="secondary" onClick={run(`/staff/products/${p.hakio_id}/authenticity/`, { assessment: f.assessment, method: f.amethod, note: f.note }, tr("Authenticity recorded."))}>{t("Record assessment")}</Button></div></div>
        <div className="border-t border-line pt-3"><Button variant="secondary" onClick={run(`/staff/products/${p.hakio_id}/cases/`, { reason: f.note }, tr("Investigation opened; product is under review."))}>{t("Open investigation (puts product under review)")}</Button></div>
      </div>}
    </Card>
  );
}

function PlanForm() { const t = useT();
  const [f, setF] = useState({ code: "", name: "", amount: "", currency: "KES", interval: "MONTH", max_org_products: "100", description: "" });
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const go = async (e: FormEvent) => { e.preventDefault(); try { await api.post("/payments/plans/", f); setMsg({ kind: "success", text: tr("Plan created.") }); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  return (
    <Card title={t("Create a plan")} description={t("HAKIO ships with no prices. You set them.")}><form onSubmit={go} className="space-y-3">{msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <div className="grid gap-3 sm:grid-cols-3"><TextField label={t("Code")} value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} /><TextField label={t("Name")} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /><TextField label={t("Max products (0 = unlimited)")} value={f.max_org_products} onChange={(e) => setF({ ...f, max_org_products: e.target.value })} /></div>
      <div className="grid gap-3 sm:grid-cols-3"><TextField label={t("Amount")} inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /><SelectField label={t("Currency")} value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value })} options={["KES", "USD", "EUR", "GBP"].map((c) => ({ value: c, label: c }))} /><SelectField label={t("Interval")} value={f.interval} onChange={(e) => setF({ ...f, interval: e.target.value })} options={[{ value: "MONTH", label: tr("Monthly") }, { value: "YEAR", label: tr("Yearly") }]} /></div>
      <TextField label={t("Description")} optional value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /><Button type="submit">{t("Create plan")}</Button></form></Card>
  );
}

const TABS: { id: string; label: string; perms: string[] }[] = [
  { id: "overview", label: tt("Overview"), perms: ["accounts.view_users", "trust.review_reports", "trust.resolve_conflicts", "products.verify_identity", "organizations.review_verification", "organizations.view_all", "roles.approve_requests", "marketplace.moderate", "payments.view_all", "plans.manage", "audit.view"] },
  { id: "products", label: tt("Products"), perms: ["products.verify_identity", "products.assess_authenticity", "trust.review_reports"] },
  { id: "reports", label: tt("Lost/stolen reports"), perms: ["trust.review_reports"] },
  { id: "conflicts", label: tt("Identity conflicts"), perms: ["trust.resolve_conflicts"] },
  { id: "evidence", label: tt("Evidence"), perms: ["products.verify_identity"] },
  { id: "orgs", label: tt("Organizations"), perms: ["organizations.review_verification"] },
  { id: "roles", label: tt("Role requests"), perms: ["roles.approve_requests"] },
  { id: "market", label: tt("Marketplace"), perms: ["marketplace.moderate"] },
  { id: "money", label: tt("Payments & plans"), perms: ["payments.view_all", "plans.manage"] },
  { id: "users", label: tt("Users"), perms: ["accounts.view_users"] },
];

interface Overview {
  roles: string[]; django_admin: boolean;
  users?: { total: number; active: number; under_review: number; suspended: number };
  products?: { total: number; open_reports: number; open_appeals: number; open_conflicts: number; evidence_waiting: number };
  organizations?: { total: number; pending: number };
  role_requests_pending?: number;
  marketplace?: { active_listings: number; open_reports: number; open_disputes: number };
}

function Stat({ label, value, onClick }: { label: string; value: number; onClick?: () => void }) {
  const body = <><span className="block text-3xl font-extrabold tracking-tight text-navy-900">{value}</span><span className="mt-1 block text-xs font-semibold text-muted">{label}</span></>;
  return onClick ? <button type="button" onClick={onClick} className="rounded-xl border border-line bg-white p-4 text-left hover:bg-navy-50">{body}</button> : <div className="rounded-xl border border-line bg-white p-4">{body}</div>;
}

function OverviewPanel({ go }: { go: (tab: string) => void }) {
  const t = useT();
  const { data, loading, error } = useFetch<Overview>("/staff/overview/");
  if (loading) return <Spinner />;
  if (error || !data) return <Alert kind="error">{error?.message ?? t("We couldn't load the overview.")}</Alert>;
  return (
    <div className="space-y-4">
      <Card title={t("Your administrator access")} description={t("What you can see here depends on the roles you hold. Every action is written to the audit log.")}>
        <ul className="flex flex-wrap gap-2">{data.roles.map((r) => <li key={r} className="rounded-full bg-navy-50 px-3 py-1.5 text-xs font-bold text-navy-900">{r.replace(/_/g, " ")}</li>)}</ul>
        {data.django_admin && <p className="mt-4 text-sm text-muted">{t("The full database admin is separate from this console.")} <a className="font-bold text-hakio-blue-dark underline" href="/django-admin/" target="_blank" rel="noreferrer">{t("Open the database admin")}</a></p>}
      </Card>
      {data.products && <Card title={t("Needs attention")}><div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label={t("Lost/stolen reports")} value={data.products.open_reports} onClick={() => go("reports")} />
        <Stat label={t("Open appeals")} value={data.products.open_appeals} onClick={() => go("reports")} />
        <Stat label={t("Identity conflicts")} value={data.products.open_conflicts} onClick={() => go("conflicts")} />
        <Stat label={t("Evidence waiting")} value={data.products.evidence_waiting} onClick={() => go("evidence")} />
      </div></Card>}
      <div className="grid gap-4 lg:grid-cols-2">
        {data.organizations && <Card title={t("Organizations")}><div className="grid gap-3 sm:grid-cols-2"><Stat label={t("Total")} value={data.organizations.total} /><Stat label={t("Waiting for verification")} value={data.organizations.pending} onClick={() => go("orgs")} /></div></Card>}
        {data.marketplace && <Card title={t("Marketplace")}><div className="grid gap-3 sm:grid-cols-3"><Stat label={t("Active listings")} value={data.marketplace.active_listings} /><Stat label={t("Listing reports")} value={data.marketplace.open_reports} onClick={() => go("market")} /><Stat label={t("Order disputes")} value={data.marketplace.open_disputes} onClick={() => go("market")} /></div></Card>}
        {data.users && <Card title={t("Users")}><div className="grid gap-3 sm:grid-cols-4"><Stat label={t("Total")} value={data.users.total} onClick={() => go("users")} /><Stat label={t("Active")} value={data.users.active} /><Stat label={t("Under review")} value={data.users.under_review} /><Stat label={t("Suspended")} value={data.users.suspended} /></div></Card>}
        {data.role_requests_pending !== undefined && <Card title={t("Role requests")}><Stat label={t("Waiting for a decision")} value={data.role_requests_pending} onClick={() => go("roles")} /></Card>}
      </div>
    </div>
  );
}

export default function Staff() { const t = useT();
  const { user } = useAuth();
  const mine = TABS.filter((t) => t.perms.some((p) => user?.permissions.includes(p)));
  const [tab, setTab] = useState(mine[0]?.id ?? "");
  const has = (p: string) => !!user?.permissions.includes(p);
  if (!mine.length) return <EmptyState title={t("Admin console")}>{t("Your account has no staff permissions.")}</EmptyState>;
  return (
    <>
      <PageHeader title={t("Admin console")}>{t("Every action here needs a written reason and is recorded in the audit log. You can't review your own items.")}</PageHeader>
      <div role="tablist" className="mb-4 flex flex-wrap gap-2">{mine.map((tb) => <button key={tb.id} role="tab" aria-selected={tab === tb.id} onClick={() => setTab(tb.id)} className={cx("rounded-lg px-3 py-2 text-sm font-semibold", tab === tb.id ? "bg-navy-900 text-white" : "bg-white text-navy-900 border border-line hover:bg-navy-50")}>{tr(tb.label)}</button>)}</div>
      <div className="space-y-4">
        {tab === "overview" && <OverviewPanel go={setTab} />}
        {tab === "products" && <ProductTools />}
        {tab === "reports" && <>
          <Queue<any> title={t("Reports awaiting review")} path="/staff/reports/" empty={tr("No reports waiting")} render={(r) => <>{P([tr("Product"), `${r.product} (${r.hakio_id})`], [tr("Kind"), r.kind], [tr("Reporter"), r.reporter], [tr("Incident"), `${r.incident_date} ${r.location}`], [tr("Police ref"), r.police_reference], [tr("Account"), r.description], [tr("Status"), r.recovery_requested ? `${r.status} (recovery requested: ${r.recovery_note})` : r.status])}<CaseAid kind="report" id={r.id} /></>}
            decisions={[{ value: "start", label: tr("Start review") }, { value: "confirm", label: tr("Confirm"), needsNote: true }, { value: "reject", label: tr("Reject"), needsNote: true }, { value: "approve_recovery", label: tr("Approve recovery"), needsNote: true }]} act={(r, d, n) => post(`/staff/reports/${r.id}/review/`, { decision: d, note: n })} />
          <Queue<any> title={t("Appeals")} path="/staff/appeals/" empty={tr("No open appeals")} render={(a) => P([tr("Product"), a.hakio_id], [tr("Report status"), a.report_status], [tr("Filed by"), a.filed_by], [tr("Reason"), a.reason])} decisions={[{ value: "overturn", label: tr("Overturn decision") }, { value: "uphold", label: tr("Uphold decision") }]} act={(a, d, n) => post(`/staff/appeals/${a.id}/review/`, { decision: d, note: n })} />
          <Queue<any> title={t("Cases and flags")} path="/staff/cases/" empty={tr("No open flags or cases")} pick={(r: any) => [...r.flags.map((f: any) => ({ ...f, kind: "flag" })), ...r.cases.map((c: any) => ({ ...c, kind: "case" }))]} render={(x) => <>{P([x.kind === "flag" ? tr("Flag") : tr("Open case"), x.hakio_id], [tr("Detail"), x.reason], [tr("From"), x.reporter ?? "staff"])}{x.kind === "flag" && <CaseAid kind="flag" id={x.id} />}</>}
            decisions={[{ value: "close", label: tr("Close case / dismiss flag") }]} act={(x, _d, n) => x.kind === "flag" ? post(`/staff/flags/${x.id}/dismiss/`, { note: n }) : post(`/staff/cases/${x.id}/close/`, { outcome: n })} /></>}
        {tab === "conflicts" && <Queue<any> title={t("Identity conflicts")} path="/staff/conflicts/" empty={tr("No open conflicts")} render={(c) => <>{P([tr("Product"), `${c.product} (${c.hakio_id})`], [tr("Identifier"), c.identifier_kind], [tr("Current holder"), c.current_owner], [tr("Claimant"), c.claimant], [tr("Claim note"), c.claim_note], [tr("Evidence files"), c.evidence_count])}<CaseAid kind="conflict" id={c.id} /></>} decisions={[{ value: "DISMISSED", label: tr("Existing record stands") }, { value: "OWNERSHIP_TRANSFERRED", label: tr("Assign ownership to claimant") }]} act={(c, d, n) => post(`/staff/conflicts/${c.id}/resolve/`, { resolution: d, note: n })} />}
        {tab === "evidence" && <Queue<any> title={t("Evidence awaiting review")} path="/staff/evidence/" empty={tr("Nothing to review")} render={(e) => <>{P([tr("Product"), `${e.product} (${e.hakio_id})`], [tr("Type"), e.kind], [tr("Uploaded"), new Date(e.created_at).toLocaleString()])}<EvidenceAid id={e.id} /></>} decisions={[{ value: "accept", label: tr("Accept") }, { value: "reject", label: tr("Reject") }]} act={(e, d, n) => post(`/staff/evidence/${e.id}/review/`, { decision: d, note: n })} />}
        {tab === "orgs" && <Queue<any> title={t("Organization verification")} path="/admin/organizations/?status=PENDING" empty={tr("No organizations waiting")} render={(o) => P([tr("Organization"), o.legal_name], [tr("Type"), o.org_type], ["Country / reg. no.", `${o.country} / ${o.registration_number || "none"}`], [tr("Email"), o.email], [tr("Website"), o.website])} decisions={[{ value: "review", label: tr("Mark under review") }, { value: "approve", label: tr("Approve") }, { value: "reject", label: tr("Reject") }]} act={(o, d, n) => post(`/admin/organizations/${o.id}/verification/`, { decision: d, note: n })} />}
        {tab === "roles" && <Queue<any> title={t("Role requests")} path="/access/role-requests/?scope=review" empty={tr("No pending requests")} render={(r) => P([tr("User"), r.user], [tr("Role"), r.role_name], [tr("Reason"), r.reason])} decisions={[{ value: "approve", label: tr("Approve") }, { value: "reject", label: tr("Reject") }]} act={(r, d, n) => post(`/access/role-requests/${r.id}/review/`, { decision: d, note: n })} />}
        {tab === "market" && <>
          <Queue<any> title={t("Risk signals (rule-based, with optional AI second opinion)")} path="/staff/marketplace/" pick={(r: any) => r.signals} empty={tr("No open signals")} render={(x) => P([tr("Listing"), x.title], [tr("Signal"), `${x.kind.replace(/_/g, " ")} (${x.source}, score ${x.score})`], ["Why", x.detail])} decisions={[{ value: "dismiss", label: tr("Dismiss (not a problem)") }, { value: "suspend", label: tr("Suspend listing") }]} act={(x, d, n) => post(`/staff/marketplace/signal/${x.id}/`, { decision: d, note: n })} />
          <Queue<any> title={t("Listing reports")} path="/staff/marketplace/" pick={(r: any) => r.reports} empty={tr("No reports")} render={(r) => P([tr("Listing"), r.title], [tr("Status"), r.status], [tr("Reason"), r.reason], [tr("Reporter"), r.reporter])} decisions={[{ value: "suspend", label: tr("Suspend listing") }, { value: "dismiss", label: tr("Dismiss") }]} act={(r, d, n) => post(`/staff/marketplace/report/${r.id}/`, { decision: d, note: n })} />
          <Queue<any> title={t("Order disputes")} path="/staff/marketplace/" pick={(r: any) => r.disputes} empty={tr("No disputes")} render={(d) => P([tr("Order"), d.title], [tr("Price"), `${d.currency} ${d.price}`], ["Buyer / seller", `@${d.buyer} / @${d.seller}`], [tr("Opened by"), d.opened_by], [tr("Reason"), d.reason])} decisions={[{ value: "CANCEL_ORDER", label: tr("Cancel order") }, { value: "RESUME_ORDER", label: tr("Resume order") }]} act={(d, o, n) => post(`/staff/marketplace/dispute/${d.id}/`, { outcome: o, note: n })} /></>}
        {tab === "money" && <>
          {has("payments.view_all") && <Queue<any> title={t("Refund requests")} path="/staff/payments/" pick={(r: any) => r.refunds} empty={tr("No open refunds")} render={(r) => P([tr("Amount"), `${r.currency} ${r.amount}`], [tr("Provider"), r.provider], [tr("Status"), r.status], [tr("Requested by"), r.requested_by], [tr("Reason"), r.reason], [tr("Automatic refunds"), r.refunds_supported ? "yes" : "no (record the reference after refunding in the provider portal)"])}
            decisions={[{ value: "approve", label: tr("Approve") }, { value: "process", label: tr("Mark refunded / issue refund"), extra: { key: "external_reference", label: tr("Provider refund reference (if refunded manually)") } }, { value: "reject", label: tr("Reject") }]} act={(r, d, n, x) => post(`/staff/refunds/${r.id}/decide/`, { decision: d, note: n, external_reference: x })} />}
          {has("plans.manage") && <PlanForm />}</>}
        {tab === "users" && <UserAdmin canManage={has("accounts.manage_status")} />}
      </div>
    </>
  );
}

function UserAdmin({ canManage }: { canManage: boolean }) { const t = useT();
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<{ id: string; email: string; username: string; status: string; account_type: string }[]>([]);
  const [err, setErr] = useState("");
  const search = async (e: FormEvent) => { e.preventDefault(); try { setRows(await api.get(`/admin/users/?q=${encodeURIComponent(q)}`)); setErr(""); } catch (x) { setErr(errMsg(x)); } };
  return (
    <Card title={t("Users")}><form onSubmit={search} className="flex items-end gap-2"><div className="flex-1"><TextField label={t("Email or username")} value={q} onChange={(e) => setQ(e.target.value)} /></div><Button type="submit">{t("Search")}</Button></form>
      {err && <div className="mt-3"><Alert kind="error">{err}</Alert></div>}
      <ul className="mt-4 space-y-3">{rows.map((u) => (canManage ? <Review key={u.id} decisions={[{ value: "SUSPENDED", label: tr("Suspend") }, { value: "UNDER_REVIEW", label: tr("Put under review") }, { value: "ACTIVE", label: tr("Reactivate") }]} onSubmit={async (d, n) => { await post(`/admin/users/${u.id}/status/`, { status: d, reason: n }); setRows((r) => r.map((x) => (x.id === u.id ? { ...x, status: d } : x))); }}>{P([tr("User"), `@${u.username}`], [tr("Email"), u.email], [tr("Status"), u.status], [tr("Type"), u.account_type])}</Review> : <li key={u.id} className="rounded-xl border border-line p-3 text-sm">{P([tr("User"), `@${u.username}`], [tr("Status"), u.status])}</li>))}</ul></Card>
  );
}
