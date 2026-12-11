import { useT, tr } from "../i18n";
import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { StatusGrid } from "../components/Statuses";
import { Alert, Button, Card, PageHeader, SelectField, Spinner, StatusBadge, TextField } from "../components/ui";
import { errMsg, useFetch } from "../hooks/useFetch";
import { API_BASE, ApiError, api, requestBlob } from "../services/api";
import type { ProductDetail, TimelineEvent } from "../types";
import { formatDate } from "../utils/validation";

type Msg = { kind: "success" | "error"; text: string } | null;

function Evidence({ p, reload }: { p: ProductDetail; reload: () => void }) { const t = useT();
  const [kind, setKind] = useState("PURCHASE");
  const [file, setFile] = useState<File | null>(null);
  const [msg, setMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);
  const upload = async (e: FormEvent) => {
    e.preventDefault(); setMsg(null);
    if (!file) return setMsg({ kind: "error", text: tr("Choose a file first.") });
    const form = new FormData(); form.append("kind", kind); form.append("file", file);
    setBusy(true);
    try { await api.postForm(`/products/${p.id}/evidence/`, form); setFile(null); setMsg({ kind: "success", text: "Uploaded. A reviewer will look at it." }); reload(); }
    catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } finally { setBusy(false); }
  };
  const open = async (id: string) => { try { window.open(URL.createObjectURL(await requestBlob(`/products/${p.id}/evidence/${id}/file/`)), "_blank", "noopener"); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  return (
    <Card title={t("Evidence")} description={t("Receipts, ownership documents and photos help reviewers verify identity and ownership. Files are private: only you and HAKIO reviewers can open them.")}>
      {msg && <div className="mb-3"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <ul className="mb-4 divide-y divide-line text-sm">{p.evidence.length === 0 && <li className="py-2 text-muted">{t("Nothing uploaded yet.")}</li>}{p.evidence.map((e) => (
        <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 py-2"><span>{e.kind.toLowerCase()} · {formatDate(e.created_at)}{e.review_note ? ` · "${e.review_note}"` : ""}</span><span className="flex items-center gap-2"><StatusBadge status={e.status === "SUBMITTED" ? "PENDING" : e.status === "ACCEPTED" ? "VERIFIED" : "REJECTED"} /><button className="text-xs font-semibold text-hakio-blue-dark underline" onClick={() => open(e.id)}>{t("View")}</button></span></li>))}</ul>
      {p.can_manage && <form onSubmit={upload} className="grid gap-3 sm:grid-cols-[1fr_2fr_auto] sm:items-end"><SelectField label={t("Type")} value={kind} onChange={(e) => setKind(e.target.value)} options={[{ value: "PURCHASE", label: tr("Purchase evidence") }, { value: "OWNERSHIP", label: tr("Ownership document") }, { value: "PHOTO", label: tr("Photograph") }, { value: "OTHER", label: tr("Other") }]} /><TextField label={t("File")} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} hint={t("Image or PDF, up to 5 MB.")} /><Button type="submit" loading={busy}>{t("Upload")}</Button></form>}
    </Card>
  );
}

function Actions({ p, reload }: { p: ProductDetail; reload: () => void }) { const t = useT();
  const nav = useNavigate();
  const [panel, setPanel] = useState<"" | "transfer" | "report" | "event">("");
  const [msg, setMsg] = useState<Msg>(null);
  const [f, setF] = useState({ to_username: "", note: "", kind: "STOLEN", description: "", incident_date: "", location: "", police_reference: "", ekind: "REPAIR", summary: "", pub: false });
  const submit = (fn: () => Promise<unknown>, ok: string) => async (e: FormEvent) => { e.preventDefault(); setMsg(null); try { await fn(); setMsg({ kind: "success", text: ok }); setPanel(""); reload(); } catch (x) { setMsg({ kind: "error", text: x instanceof ApiError && x.code === "transfer_blocked" ? tr("This product can't change hands while its security status is unresolved.") : errMsg(x) }); } };
  if (!p.can_manage) return null;
  return (
    <Card title={t("Actions")}>
      {msg && <div className="mb-3"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => nav(`/app/sell?product=${p.id}`)}>{t("Sell on the marketplace")}</Button>
        <Button variant="secondary" onClick={() => setPanel("transfer")}>{t("Transfer ownership")}</Button>
        <Button variant="secondary" onClick={() => setPanel("event")}>{t("Add a history entry")}</Button>
        <Button variant="danger" onClick={() => setPanel("report")}>{t("Report lost or stolen")}</Button>
      </div>
      {panel === "transfer" && <form onSubmit={submit(() => api.post(`/products/${p.id}/transfers/`, { to_username: f.to_username, note: f.note }), tr("Transfer offered. They must accept it."))} className="mt-4 space-y-3 border-t border-line pt-4"><TextField label={t("Recipient's HAKIO username")} value={f.to_username} onChange={(e) => setF({ ...f, to_username: e.target.value })} /><TextField label={t("Note")} optional value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /><Button type="submit">{t("Send transfer")}</Button></form>}
      {panel === "event" && <form onSubmit={submit(() => api.post(`/products/${p.id}/events/`, { kind: f.ekind, summary: f.summary, public: f.pub }), tr("Added."))} className="mt-4 space-y-3 border-t border-line pt-4"><SelectField label={t("Kind")} value={f.ekind} onChange={(e) => setF({ ...f, ekind: e.target.value })} options={[{ value: "REPAIR", label: tr("Repair or maintenance") }, { value: "WARRANTY", label: tr("Warranty") }, { value: "CONDITION_CHANGED", label: tr("Condition") }]} /><TextField label={t("What happened")} value={f.summary} onChange={(e) => setF({ ...f, summary: e.target.value })} /><label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-navy-900" checked={f.pub} onChange={(e) => setF({ ...f, pub: e.target.checked })} />{t("Show on the public passport (labelled \"reported by owner, unverified\")")}</label><Button type="submit">{t("Add")}</Button></form>}
      {panel === "report" && <form onSubmit={submit(() => api.post(`/products/${p.id}/reports/`, { kind: f.kind, description: f.description, incident_date: f.incident_date, location: f.location, police_reference: f.police_reference }), tr("Report submitted. The product is flagged while HAKIO reviews it."))} className="mt-4 space-y-3 border-t border-line pt-4">
        <Alert kind="warning">{t("Reporting stops this product being listed or transferred until it's reviewed. A report is an allegation until HAKIO staff confirm it. False reports can lead to account action.")}</Alert>
        <SelectField label={t("What happened")} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} options={[{ value: "STOLEN", label: tr("It was stolen") }, { value: "LOST", label: "I lost it" }]} />
        <TextField label={t("Describe what happened")} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} hint={t("At least 20 characters.")} />
        <div className="grid gap-3 sm:grid-cols-3"><TextField label={t("Date")} type="date" value={f.incident_date} onChange={(e) => setF({ ...f, incident_date: e.target.value })} /><TextField label={t("Where")} optional value={f.location} onChange={(e) => setF({ ...f, location: e.target.value })} /><TextField label={t("Police OB number")} optional value={f.police_reference} onChange={(e) => setF({ ...f, police_reference: e.target.value })} /></div>
        <Button type="submit" variant="danger">{t("Submit report")}</Button></form>}
    </Card>
  );
}

export default function ProductDetailPage() { const t = useT();
  const { id = "" } = useParams();
  const { data: p, error, loading, reload } = useFetch<ProductDetail>(`/products/${id}/`);
  const events = useFetch<TimelineEvent[]>(`/products/${id}/events/`);
  if (loading) return <Spinner />;
  if (error || !p) return <Alert kind="error">{error?.status === 404 ? tr("Product not found.") : error?.message}</Alert>;
  return (
    <>
      <PageHeader title={`${p.brand} ${p.model}`}><span className="font-mono">{p.hakio_id}</span> · <Link className="font-semibold text-hakio-blue-dark underline" to={`/p/${p.hakio_id}`}>{t("public passport")}</Link></PageHeader>
      <div className="space-y-4">
        <Card title={t("Status")} description={t("Four separate checks. None implies another.")}><StatusGrid s={p.statuses} />
          {p.security_history.length > 0 && <details className="mt-3 text-sm"><summary className="cursor-pointer font-semibold text-navy-900">{t("Security history")}</summary><ul className="mt-2 space-y-1 text-xs text-muted">{p.security_history.map((h, i) => <li key={i}>{formatDate(h.at)}: {t("{from} to {to}", { from: h.from.toLowerCase().replace("_", " "), to: h.to.toLowerCase().replace("_", " ") })} {h.reason && `(${h.reason})`}</li>)}</ul></details>}</Card>
        <Card title={t("Identifiers")} description={t("Manufacturer identifiers. These can't be edited; contact HAKIO support to correct a mistake.")}>
          <ul className="text-sm">{p.identifiers.map((i) => <li key={i.kind} className="flex justify-between border-b border-line py-1.5"><span className="text-muted">{i.kind}</span><span className="font-mono">{i.value}</span></li>)}</ul>
          {p.ownership && <p className="mt-3 text-sm">{t("Held by")} <b>{p.ownership.label}</b> · {p.ownership.status.toLowerCase()} {t("· since")} {formatDate(p.ownership.since)}</p>}
          <img src={`${API_BASE}/passport/${p.hakio_id}/qr.svg`} alt={t("QR code for {id}", { id: p.hakio_id })} className="mt-3 h-28 w-28" /><p className="text-xs text-muted">{t("Print this QR code and attach it to the device or its box.")}</p>
        </Card>
        <Actions p={p} reload={reload} />
        <Evidence p={p} reload={reload} />
        <Card title={t("History")}><ol className="space-y-3">{(events.data ?? []).map((e, i) => <li key={i} className="border-l-2 border-navy-100 pl-4"><p className="text-sm font-semibold text-navy-900">{e.summary}</p><p className="text-xs text-muted">{formatDate(e.occurred_at)} · {e.source.toLowerCase()}{e.organization ? ` · ${e.organization}` : ""}{e.visibility && e.visibility !== "PUBLIC" ? ` · ${e.visibility.toLowerCase()} only` : ""}</p></li>)}</ol></Card>
      </div>
    </>
  );
}
