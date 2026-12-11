import { useT, tr } from "../i18n";
import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { StatusGrid } from "../components/Statuses";
import { Alert, Button, Card, EmptyState, PageHeader, SelectField, Spinner, TextField } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { errMsg, useFetch } from "../hooks/useFetch";
import { ApiError, api } from "../services/api";
import type { ProductDetail, ProductSummary, TransferT } from "../types";

function Transfers() { const t = useT();
  const { data, reload } = useFetch<TransferT[]>("/transfers/");
  const [err, setErr] = useState("");
  const rows = (data ?? []).filter((t) => t.status === "PENDING");
  if (!rows.length) return null;
  const act = async (id: string, a: string) => { try { await api.post(`/transfers/${id}/${a}/`); reload(); } catch (x) { setErr(errMsg(x)); } };
  return (
    <Card title={t("Transfers waiting")} description={t("Accepting makes you the current owner. Check the device matches its HAKIO ID first.")}>
      {err && <Alert kind="error">{err}</Alert>}
      <ul className="divide-y divide-line">{rows.map((tr) => (
        <li key={tr.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
          <span><b className="text-navy-900">{tr.product}</b> <span className="font-mono text-xs text-muted">{tr.hakio_id}</span><br /><span className="text-xs text-muted">{tr.direction === "in" ? `from @${tr.from}` : `to @${tr.to}`} {t("· expires")} {new Date(tr.expires_at).toLocaleDateString()}</span></span>
          <span className="flex gap-2">{tr.direction === "in" ? <><Button onClick={() => act(tr.id, "accept")}>{t("Accept")}</Button><Button variant="secondary" onClick={() => act(tr.id, "decline")}>{t("Decline")}</Button></> : <Button variant="secondary" onClick={() => act(tr.id, "cancel")}>{t("Cancel")}</Button>}</span>
        </li>))}</ul>
    </Card>
  );
}

export default function Products() { const t = useT();
  const { data, loading, error } = useFetch<ProductSummary[]>("/products/");
  return (
    <>
      <PageHeader title={t("My products")}>{t("Every device you register gets its own permanent HAKIO ID, which stays with it through resale.")}</PageHeader>
      <div className="space-y-4">
        <Transfers />
        <div className="flex justify-end"><Link to="/app/products/new" className="rounded-lg bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-800">{t("Register a product")}</Link></div>
        {loading ? <Spinner /> : error ? <Alert kind="error">{error.message}</Alert> : !data?.length ? <EmptyState title={t("No products yet")} action={<Link to="/app/products/new" className="font-semibold text-hakio-blue-dark underline">{t("Register your first laptop or phone")}</Link>}>{t("You'll need its serial number (laptop) or IMEI (phone).")}</EmptyState> : (
          <ul className="grid gap-4 md:grid-cols-2">{data.map((p) => (
            <li key={p.id}><Link to={`/app/products/${p.id}`} className="group block h-full overflow-hidden rounded-2xl border border-line bg-white transition-all hover:-translate-y-1 hover:shadow-xl">
              <div className="relative h-36 overflow-hidden bg-[#edf2ec]"><img src={p.category === "SMARTPHONE" ? "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?auto=format&fit=crop&w=800&q=80" : "https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=800&q=80"} alt={p.category === "SMARTPHONE" ? tr("Smartphone") : tr("Laptop")} className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"/><span className="absolute left-3 top-3 rounded-full bg-white/90 px-3 py-1 text-[10px] font-extrabold uppercase tracking-wider text-navy-900">{p.category.toLowerCase()}</span></div>
              <div className="p-4"><div className="mb-2 flex flex-wrap items-baseline justify-between gap-2"><p className="font-bold text-navy-900">{p.brand} {p.model}</p><span className="font-mono text-xs text-muted">{p.hakio_id}</span></div>
              <p className="mb-3 text-xs text-muted">{p.ownership_label ? tr("Held by {name}", { name: p.ownership_label }) : tr("Your registered product")}</p><StatusGrid s={p.statuses} compact /></div></Link></li>))}</ul>)}
      </div>
    </>
  );
}

export function RegisterProduct() { const t = useT();
  const nav = useNavigate();
  const { user } = useAuth();
  const orgs = (user?.organizations ?? []).filter((o) => o.permissions.includes("org.products.manage"));
  const [f, setF] = useState({ category: "LAPTOP", brand: "", model_name: "", serial: "", imei: "", imei2: "", color: "", storage_gb: "", ram_gb: "", condition: "GOOD", organization_id: "", claim_note: "", declare: false });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [conflict, setConflict] = useState<{ id: string; message: string } | null>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const phone = f.category === "SMARTPHONE";
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault(); setMsg(""); setConflict(null);
    const v: Record<string, string> = {};
    if (f.brand.trim().length < 2) v.brand = tr("Enter the brand.");
    if (!f.model_name.trim()) v.model_name = tr("Enter the model.");
    if (phone && !/^\d{15}$/.test(f.imei.replace(/[\s-]/g, ""))) v.imei = tr("Enter the 15-digit IMEI (dial *#06#).");
    if (!phone && f.serial.trim().length < 5) v.serial = tr("Enter the serial number.");
    if (!f.declare) v.declare = tr("Confirm you own this device or are authorised to register it.");
    setErrors(v); if (Object.keys(v).length) return;
    const identifiers = phone ? [{ kind: "IMEI", value: f.imei }, ...(f.imei2 ? [{ kind: "IMEI2", value: f.imei2 }] : []), ...(f.serial ? [{ kind: "SERIAL", value: f.serial }] : [])] : [{ kind: "SERIAL", value: f.serial }];
    setBusy(true);
    try {
      const p = await api.post<ProductDetail>("/products/", { category: f.category, brand: f.brand, model_name: f.model_name, identifiers, condition: f.condition,
        attributes: { color: f.color, storage_gb: f.storage_gb, ram_gb: f.ram_gb }, organization_id: f.organization_id || undefined, claim_note: f.claim_note, declare_ownership: f.declare });
      nav(`/app/products/${p.id}`);
    } catch (x) {
      if (x instanceof ApiError) {
        if (x.code === "identifier_conflict") setConflict({ id: String(x.details.conflict_id ?? ""), message: x.message });
        else if (x.code === "already_registered_by_you") nav(`/app/products/${x.details.product_id}`);
        else { const fe = x.fieldErrors; setErrors({ ...fe, ...(fe.identifiers ? { serial: fe.identifiers, imei: fe.identifiers } : {}) }); setMsg(x.code === "validation_error" ? tr("Please correct the highlighted fields.") : x.message); }
      } else setMsg(tr("We couldn't reach HAKIO."));
    } finally { setBusy(false); }
  }
  return (
    <>
      <PageHeader title={t("Register a product")}>{t("Registering creates a HAKIO identity and records you as the claimed owner. It isn't proof of ownership until it's verified.")}</PageHeader>
      <Card>
        <form onSubmit={submit} noValidate className="space-y-4">
          {msg && <Alert kind="error">{msg}</Alert>}
          {conflict && <Alert kind="warning" title={t("This device is already registered")}>{conflict.message} {t("Open")} <Link className="font-semibold underline" to="/app/reports">{t("Cases")}</Link> {t("to add proof.")}</Alert>}
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField label={t("Type")} value={f.category} onChange={set("category")} options={[{ value: "LAPTOP", label: tr("Laptop") }, { value: "SMARTPHONE", label: tr("Smartphone") }]} />
            {orgs.length > 0 && <SelectField label={t("Register for")} value={f.organization_id} onChange={set("organization_id")} options={[{ value: "", label: tr("Myself") }, ...orgs.map((o) => ({ value: o.id, label: o.name }))]} />}
          </div>
          <div className="grid gap-4 sm:grid-cols-2"><TextField label={t("Brand")} value={f.brand} onChange={set("brand")} error={errors.brand} /><TextField label={t("Model")} value={f.model_name} onChange={set("model_name")} error={errors.model_name} /></div>
          {phone ? <div className="grid gap-4 sm:grid-cols-2"><TextField label={t("IMEI")} inputMode="numeric" value={f.imei} onChange={set("imei")} error={errors.imei} hint={t("Dial *#06# or see Settings > About.")} /><TextField label={t("Second IMEI")} optional inputMode="numeric" value={f.imei2} onChange={set("imei2")} error={errors.imei2} /></div>
            : <TextField label={t("Serial number")} value={f.serial} onChange={set("serial")} error={errors.serial} hint={t("On the underside label or in system information.")} />}
          <div className="grid gap-4 sm:grid-cols-4"><TextField label={t("Colour")} optional value={f.color} onChange={set("color")} />{phone ? <TextField label={t("Storage (GB)")} optional inputMode="numeric" value={f.storage_gb} onChange={set("storage_gb")} /> : <TextField label={t("RAM (GB)")} optional inputMode="numeric" value={f.ram_gb} onChange={set("ram_gb")} />}
            <SelectField label={t("Condition")} value={f.condition} onChange={set("condition")} options={["NEW", "LIKE_NEW", "GOOD", "FAIR", "POOR"].map((v) => ({ value: v, label: v.replace("_", " ").toLowerCase() }))} /></div>
          <TextField label={t("Anything that helps prove your claim")} optional value={f.claim_note} onChange={set("claim_note")} hint={t("Only used if someone else has already registered this device.")} />
          <div><label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-navy-900" checked={f.declare} onChange={(e) => setF({ ...f, declare: e.target.checked })} />{t("I own this device, or I'm authorised to register it for my organization.")}</label>{errors.declare && <p className="mt-1 text-sm text-danger">{errors.declare}</p>}</div>
          <Button type="submit" loading={busy}>{t("Register product")}</Button>
        </form>
      </Card>
    </>
  );
}
