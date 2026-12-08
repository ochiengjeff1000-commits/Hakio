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
function CaseAid({ kind, id }: { kind: "report" | "conflict"; id: string }) {
  const ai = useAIStatus();
  const [out, setOut] = useState<{ summary: string; inconsistencies: string[]; questions: string[]; draft_note: string; note: string } | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (!ai?.features?.case_summary) return null;
  const go = async () => { setBusy(true); setErr(""); try { setOut(await api.post("/ai/staff/case-summary/", { kind, id })); } catch (x) { setErr(errMsg(x)); } finally { setBusy(false); } };
  return (
    <div className="mt-3 rounded-lg border border-line bg-navy-50 p-3">
      {!out ? <Button type="button" variant="secondary" loading={busy} onClick={go}>AI summary</Button> : (
        <div className="space-y-2 text-sm"><p>{out.summary}</p>
          {out.inconsistencies.length > 0 && <div><p className="font-semibold text-navy-900">Possible gaps or inconsistencies</p><ul className="list-disc pl-5">{out.inconsistencies.map((x) => <li key={x}>{x}</li>)}</ul></div>}
          {out.questions.length > 0 && <div><p className="font-semibold text-navy-900">Questions worth asking</p><ul className="list-disc pl-5">{out.questions.map((x) => <li key={x}>{x}</li>)}</ul></div>}
          <p className="text-xs"><b>Draft note (edit before use):</b> {out.draft_note}</p><p className="text-xs text-muted">{out.note}</p></div>)}
      {err && <p className="mt-2 text-sm text-danger">{err}</p>}
    </div>
  );
}

function EvidenceAid({ id }: { id: string }) {
  const ai = useAIStatus();
  const [out, setOut] = useState<{ identifier_match: string; matched: string[]; extracted: Record<string, string | null>; note: string } | null>(null);
  const [err, setErr] = useState("");
  if (!ai?.evidence_processing) return null;
  const go = async () => { setErr(""); try { setOut(await api.post("/ai/staff/evidence-check/", { evidence_id: id })); } catch (x) { setErr(errMsg(x)); } };
  return (
    <div className="mt-3 rounded-lg border border-line bg-navy-50 p-3 text-sm">
      {!out ? <Button type="button" variant="secondary" onClick={go}>Read receipt with AI</Button> : (
        <div className="space-y-1"><p className="font-semibold text-navy-900">Identifier on document vs registered: {out.identifier_match.replace("_", " ").toLowerCase()}</p>
          <p className="text-xs">{Object.entries(out.extracted).filter(([, v]) => v).map(([k, v]) => `${k.replace("_", " ")}: ${v}`).join(" · ")}</p><p className="text-xs text-muted">{out.note}</p></div>)}
      {err && <p className="mt-2 text-sm text-danger">{err}</p>}
    </div>
  );
}

type Decision = { value: string; label: string; needsNote?: boolean; extra?: { key: string; label: string } };

/** One reviewable item: shows details, lets a reviewer pick a decision, requires a written reason, and calls the real endpoint. */
function Review({ children, decisions, onSubmit }: { children: ReactNode; decisions: Decision[]; onSubmit: (d: string, note: string, extra: string) => Promise<void> }) {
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
        <SelectField label="Decision" value={d} onChange={(e) => setD(e.target.value)} options={decisions.map((x) => ({ value: x.value, label: x.label }))} />
        <div className="space-y-2">{cur.extra && <TextField label={cur.extra.label} value={extra} onChange={(e) => setExtra(e.target.value)} />}<TextField label="Written reason (kept in the audit log)" value={note} onChange={(e) => setNote(e.target.value)} /></div>
        <Button type="submit" loading={busy}>Submit</Button>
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

function ProductTools() {
  const [q, setQ] = useState("");
  const [p, setP] = useState<(ProductDetail & { staff: { open_conflicts: number; open_reports: number; open_cases: number } }) | null>(null);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [f, setF] = useState({ note: "", method: "", assessment: "AUTHENTIC", amethod: "PHYSICAL_INSPECTION" });
  const find = async (e: FormEvent) => { e.preventDefault(); setMsg(null); setP(null); try { setP(await api.get(`/staff/products/lookup/?q=${encodeURIComponent(q)}`)); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  const run = (url: string, body: object, ok: string) => async () => { setMsg(null); try { await post(url, body); setMsg({ kind: "success", text: ok }); setP(await api.get(`/staff/products/lookup/?q=${p!.hakio_id}`)); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  return (
    <Card title="Look up a product" description="Search by HAKIO ID or exact serial/IMEI. Lookups are audit-logged.">
      <form onSubmit={find} className="flex items-end gap-2"><div className="flex-1"><TextField label="HAKIO ID, serial or IMEI" value={q} onChange={(e) => setQ(e.target.value)} /></div><Button type="submit">Find</Button></form>
      {msg && <div className="mt-3"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      {p && <div className="mt-4 space-y-3">
        {P(["Product", `${p.brand} ${p.model}`], ["HAKIO ID", p.hakio_id], ["Identifiers", p.identifiers.map((i) => `${i.kind} ${i.value}`).join(" · ")], ["Held by", p.ownership?.label], ["Open conflicts / reports / cases", `${p.staff.open_conflicts} / ${p.staff.open_reports} / ${p.staff.open_cases}`])}
        <StatusGrid s={p.statuses} />
        <div className="grid gap-2 sm:grid-cols-2"><TextField label="Note (required)" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /><TextField label="Identity method (e.g. receipt matched serial)" value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })} /></div>
        <div className="flex flex-wrap gap-2"><Button onClick={run(`/staff/products/${p.hakio_id}/identity/`, { decision: "verify", method: f.method, note: f.note }, "Identity verified.")}>Verify identity</Button><Button variant="danger" onClick={run(`/staff/products/${p.hakio_id}/identity/`, { decision: "reject", note: f.note }, "Identity rejected.")}>Reject identity</Button><Button variant="secondary" onClick={run(`/staff/products/${p.hakio_id}/ownership/`, { note: f.note }, "Ownership verified.")}>Verify ownership</Button></div>
        <div className="grid gap-2 border-t border-line pt-3 sm:grid-cols-3"><SelectField label="Authenticity" value={f.assessment} onChange={(e) => setF({ ...f, assessment: e.target.value })} options={["AUTHENTIC", "COUNTERFEIT", "INCONCLUSIVE"].map((v) => ({ value: v, label: v.toLowerCase() }))} /><SelectField label="Method" value={f.amethod} onChange={(e) => setF({ ...f, amethod: e.target.value })} options={[{ value: "PHYSICAL_INSPECTION", label: "Physical inspection" }, { value: "PARTNER_ATTESTATION", label: "Partner attestation" }]} /><div className="flex items-end"><Button variant="secondary" onClick={run(`/staff/products/${p.hakio_id}/authenticity/`, { assessment: f.assessment, method: f.amethod, note: f.note }, "Authenticity recorded.")}>Record assessment</Button></div></div>
        <div className="border-t border-line pt-3"><Button variant="secondary" onClick={run(`/staff/products/${p.hakio_id}/cases/`, { reason: f.note }, "Investigation opened; product is under review.")}>Open investigation (puts product under review)</Button></div>
      </div>}
    </Card>
  );
}

function PlanForm() {
  const [f, setF] = useState({ code: "", name: "", amount: "", currency: "KES", interval: "MONTH", max_org_products: "100", description: "" });
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const go = async (e: FormEvent) => { e.preventDefault(); try { await api.post("/payments/plans/", f); setMsg({ kind: "success", text: "Plan created." }); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  return (
    <Card title="Create a plan" description="HAKIO ships with no prices. You set them."><form onSubmit={go} className="space-y-3">{msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <div className="grid gap-3 sm:grid-cols-3"><TextField label="Code" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} /><TextField label="Name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /><TextField label="Max products (0 = unlimited)" value={f.max_org_products} onChange={(e) => setF({ ...f, max_org_products: e.target.value })} /></div>
      <div className="grid gap-3 sm:grid-cols-3"><TextField label="Amount" inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /><SelectField label="Currency" value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value })} options={["KES", "USD", "EUR", "GBP"].map((c) => ({ value: c, label: c }))} /><SelectField label="Interval" value={f.interval} onChange={(e) => setF({ ...f, interval: e.target.value })} options={[{ value: "MONTH", label: "Monthly" }, { value: "YEAR", label: "Yearly" }]} /></div>
      <TextField label="Description" optional value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /><Button type="submit">Create plan</Button></form></Card>
  );
}

const TABS: { id: string; label: string; perms: string[] }[] = [
  { id: "products", label: "Products", perms: ["products.verify_identity", "products.assess_authenticity", "trust.review_reports"] },
  { id: "reports", label: "Lost/stolen reports", perms: ["trust.review_reports"] },
  { id: "conflicts", label: "Identity conflicts", perms: ["trust.resolve_conflicts"] },
  { id: "evidence", label: "Evidence", perms: ["products.verify_identity"] },
  { id: "orgs", label: "Organizations", perms: ["organizations.review_verification"] },
  { id: "roles", label: "Role requests", perms: ["roles.approve_requests"] },
  { id: "market", label: "Marketplace", perms: ["marketplace.moderate"] },
  { id: "money", label: "Payments & plans", perms: ["payments.view_all", "plans.manage"] },
  { id: "users", label: "Users", perms: ["accounts.view_users"] },
];

export default function Staff() {
  const { user } = useAuth();
  const mine = TABS.filter((t) => t.perms.some((p) => user?.permissions.includes(p)));
  const [tab, setTab] = useState(mine[0]?.id ?? "");
  const has = (p: string) => !!user?.permissions.includes(p);
  if (!mine.length) return <EmptyState title="Staff console">Your account has no staff permissions.</EmptyState>;
  return (
    <>
      <PageHeader title="Staff console">Every action here needs a written reason and is recorded in the audit log. You can't review your own items.</PageHeader>
      <div role="tablist" className="mb-4 flex flex-wrap gap-2">{mine.map((t) => <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)} className={cx("rounded-lg px-3 py-2 text-sm font-semibold", tab === t.id ? "bg-navy-900 text-white" : "bg-white text-navy-900 border border-line hover:bg-navy-50")}>{t.label}</button>)}</div>
      <div className="space-y-4">
        {tab === "products" && <ProductTools />}
        {tab === "reports" && <>
          <Queue<any> title="Reports awaiting review" path="/staff/reports/" empty="No reports waiting" render={(r) => <>{P(["Product", `${r.product} (${r.hakio_id})`], ["Kind", r.kind], ["Reporter", r.reporter], ["Incident", `${r.incident_date} ${r.location}`], ["Police ref", r.police_reference], ["Account", r.description], ["Status", r.recovery_requested ? `${r.status} (recovery requested: ${r.recovery_note})` : r.status])}<CaseAid kind="report" id={r.id} /></>}
            decisions={[{ value: "start", label: "Start review" }, { value: "confirm", label: "Confirm", needsNote: true }, { value: "reject", label: "Reject", needsNote: true }, { value: "approve_recovery", label: "Approve recovery", needsNote: true }]} act={(r, d, n) => post(`/staff/reports/${r.id}/review/`, { decision: d, note: n })} />
          <Queue<any> title="Appeals" path="/staff/appeals/" empty="No open appeals" render={(a) => P(["Product", a.hakio_id], ["Report status", a.report_status], ["Filed by", a.filed_by], ["Reason", a.reason])} decisions={[{ value: "overturn", label: "Overturn decision" }, { value: "uphold", label: "Uphold decision" }]} act={(a, d, n) => post(`/staff/appeals/${a.id}/review/`, { decision: d, note: n })} />
          <Queue<any> title="Cases and flags" path="/staff/cases/" empty="No open flags or cases" pick={(r: any) => [...r.flags.map((f: any) => ({ ...f, kind: "flag" })), ...r.cases.map((c: any) => ({ ...c, kind: "case" }))]} render={(x) => P([x.kind === "flag" ? "Flag" : "Open case", x.hakio_id], ["Detail", x.reason], ["From", x.reporter ?? "staff"])}
            decisions={[{ value: "close", label: "Close case / dismiss flag" }]} act={(x, _d, n) => x.kind === "flag" ? post(`/staff/flags/${x.id}/dismiss/`, { note: n }) : post(`/staff/cases/${x.id}/close/`, { outcome: n })} /></>}
        {tab === "conflicts" && <Queue<any> title="Identity conflicts" path="/staff/conflicts/" empty="No open conflicts" render={(c) => <>{P(["Product", `${c.product} (${c.hakio_id})`], ["Identifier", c.identifier_kind], ["Current holder", c.current_owner], ["Claimant", c.claimant], ["Claim note", c.claim_note], ["Evidence files", c.evidence_count])}<CaseAid kind="conflict" id={c.id} /></>} decisions={[{ value: "DISMISSED", label: "Existing record stands" }, { value: "OWNERSHIP_TRANSFERRED", label: "Assign ownership to claimant" }]} act={(c, d, n) => post(`/staff/conflicts/${c.id}/resolve/`, { resolution: d, note: n })} />}
        {tab === "evidence" && <Queue<any> title="Evidence awaiting review" path="/staff/evidence/" empty="Nothing to review" render={(e) => <>{P(["Product", `${e.product} (${e.hakio_id})`], ["Type", e.kind], ["Uploaded", new Date(e.created_at).toLocaleString()])}<EvidenceAid id={e.id} /></>} decisions={[{ value: "accept", label: "Accept" }, { value: "reject", label: "Reject" }]} act={(e, d, n) => post(`/staff/evidence/${e.id}/review/`, { decision: d, note: n })} />}
        {tab === "orgs" && <Queue<any> title="Organization verification" path="/admin/organizations/?status=PENDING" empty="No organizations waiting" render={(o) => P(["Organization", o.legal_name], ["Type", o.org_type], ["Country / reg. no.", `${o.country} / ${o.registration_number || "none"}`], ["Email", o.email], ["Website", o.website])} decisions={[{ value: "review", label: "Mark under review" }, { value: "approve", label: "Approve" }, { value: "reject", label: "Reject" }]} act={(o, d, n) => post(`/admin/organizations/${o.id}/verification/`, { decision: d, note: n })} />}
        {tab === "roles" && <Queue<any> title="Role requests" path="/access/role-requests/?scope=review" empty="No pending requests" render={(r) => P(["User", r.user], ["Role", r.role_name], ["Reason", r.reason])} decisions={[{ value: "approve", label: "Approve" }, { value: "reject", label: "Reject" }]} act={(r, d, n) => post(`/access/role-requests/${r.id}/review/`, { decision: d, note: n })} />}
        {tab === "market" && <>
          <Queue<any> title="Risk signals (rule-based, with optional AI second opinion)" path="/staff/marketplace/" pick={(r: any) => r.signals} empty="No open signals" render={(x) => P(["Listing", x.title], ["Signal", `${x.kind.replace(/_/g, " ")} (${x.source}, score ${x.score})`], ["Why", x.detail])} decisions={[{ value: "dismiss", label: "Dismiss (not a problem)" }, { value: "suspend", label: "Suspend listing" }]} act={(x, d, n) => post(`/staff/marketplace/signal/${x.id}/`, { decision: d, note: n })} />
          <Queue<any> title="Listing reports" path="/staff/marketplace/" pick={(r: any) => r.reports} empty="No reports" render={(r) => P(["Listing", r.title], ["Status", r.status], ["Reason", r.reason], ["Reporter", r.reporter])} decisions={[{ value: "suspend", label: "Suspend listing" }, { value: "dismiss", label: "Dismiss" }]} act={(r, d, n) => post(`/staff/marketplace/report/${r.id}/`, { decision: d, note: n })} />
          <Queue<any> title="Order disputes" path="/staff/marketplace/" pick={(r: any) => r.disputes} empty="No disputes" render={(d) => P(["Order", d.title], ["Price", `${d.currency} ${d.price}`], ["Buyer / seller", `@${d.buyer} / @${d.seller}`], ["Opened by", d.opened_by], ["Reason", d.reason])} decisions={[{ value: "CANCEL_ORDER", label: "Cancel order" }, { value: "RESUME_ORDER", label: "Resume order" }]} act={(d, o, n) => post(`/staff/marketplace/dispute/${d.id}/`, { outcome: o, note: n })} /></>}
        {tab === "money" && <>
          {has("payments.view_all") && <Queue<any> title="Refund requests" path="/staff/payments/" pick={(r: any) => r.refunds} empty="No open refunds" render={(r) => P(["Amount", `${r.currency} ${r.amount}`], ["Provider", r.provider], ["Status", r.status], ["Requested by", r.requested_by], ["Reason", r.reason], ["Automatic refunds", r.refunds_supported ? "yes" : "no (record the reference after refunding in the provider portal)"])}
            decisions={[{ value: "approve", label: "Approve" }, { value: "process", label: "Mark refunded / issue refund", extra: { key: "external_reference", label: "Provider refund reference (if refunded manually)" } }, { value: "reject", label: "Reject" }]} act={(r, d, n, x) => post(`/staff/refunds/${r.id}/decide/`, { decision: d, note: n, external_reference: x })} />}
          {has("plans.manage") && <PlanForm />}</>}
        {tab === "users" && <UserAdmin canManage={has("accounts.manage_status")} />}
      </div>
    </>
  );
}

function UserAdmin({ canManage }: { canManage: boolean }) {
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<{ id: string; email: string; username: string; status: string; account_type: string }[]>([]);
  const [err, setErr] = useState("");
  const search = async (e: FormEvent) => { e.preventDefault(); try { setRows(await api.get(`/admin/users/?q=${encodeURIComponent(q)}`)); setErr(""); } catch (x) { setErr(errMsg(x)); } };
  return (
    <Card title="Users"><form onSubmit={search} className="flex items-end gap-2"><div className="flex-1"><TextField label="Email or username" value={q} onChange={(e) => setQ(e.target.value)} /></div><Button type="submit">Search</Button></form>
      {err && <div className="mt-3"><Alert kind="error">{err}</Alert></div>}
      <ul className="mt-4 space-y-3">{rows.map((u) => (canManage ? <Review key={u.id} decisions={[{ value: "SUSPENDED", label: "Suspend" }, { value: "UNDER_REVIEW", label: "Put under review" }, { value: "ACTIVE", label: "Reactivate" }]} onSubmit={async (d, n) => { await post(`/admin/users/${u.id}/status/`, { status: d, reason: n }); setRows((r) => r.map((x) => (x.id === u.id ? { ...x, status: d } : x))); }}>{P(["User", `@${u.username}`], ["Email", u.email], ["Status", u.status], ["Type", u.account_type])}</Review> : <li key={u.id} className="rounded-xl border border-line p-3 text-sm">{P(["User", `@${u.username}`], ["Status", u.status])}</li>))}</ul></Card>
  );
}
