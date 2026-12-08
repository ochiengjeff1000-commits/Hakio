import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, EmptyState, PageHeader, SelectField, Spinner, StatusBadge, TextField } from "../components/ui";
import { useMeta } from "../hooks/useMeta";
import { errMsg, useFetch } from "../hooks/useFetch";
import { ApiError, api } from "../services/api";
import type { Listing, ProductSummary } from "../types";
import { money } from "./Marketplace";
import { useT } from "../i18n";
import { useAIStatus } from "../components/AIBits";

const REASONS: Record<string, string> = {
  no_seller_profile: "Create your seller profile first.", not_current_owner: "You aren't the current owner.", account_not_active: "Your account isn't active.",
  open_identity_conflict: "Someone else has claimed this device's identifier; HAKIO is reviewing.", identity_rejected: "This product's identity was rejected on review.",
  identity_not_verified: "This marketplace requires HAKIO-verified identity.", transfer_pending: "A transfer is pending for this product.", already_listed: "It's already listed.",
  order_in_progress: "An order is in progress.",
};
const why = (r: string) => REASONS[r] ?? (r.startsWith("security_status_") ? "Its security status is unresolved, so it can't be sold right now." : r);

function SellerProfile({ onDone }: { onDone: () => void }) {
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const go = async (e: FormEvent) => { e.preventDefault(); setErr(""); try { await api.post("/marketplace/seller-profile/", { display_name: name }); onDone(); } catch (x) { setErr(x instanceof ApiError && x.fieldErrors.display_name ? x.fieldErrors.display_name : errMsg(x)); } };
  return <Card title="Become a seller" description="Choose the name buyers see. Your email and phone are never shown."><form onSubmit={go} className="max-w-sm space-y-3">{err && <Alert kind="error">{err}</Alert>}<TextField label="Display name" value={name} onChange={(e) => setName(e.target.value)} /><Button type="submit">Create seller profile</Button></form></Card>;
}

function NewListing({ products, preset, onDone }: { products: ProductSummary[]; preset: string; onDone: () => void }) {
  const t = useT();
  const ai = useAIStatus();
  const [drafting, setDrafting] = useState(false);
  const { meta } = useMeta();
  const [f, setF] = useState({ product_id: preset, title: "", description: "", price: "", currency: "KES", country: "KE", city: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [blockers, setBlockers] = useState<string[]>([]);
  const [msg, setMsg] = useState("");
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const pick = async (id: string) => { setF({ ...f, product_id: id }); setBlockers([]); if (id) try { const r = await api.get(`/marketplace/products/${id}/eligibility/`); setBlockers(r.reasons.filter((x: string) => x !== "already_listed")); } catch { /* shown on submit */ } };
  async function draft() { setDrafting(true); setMsg(""); try { const r = await api.post("/ai/listing-draft/", { product_id: f.product_id }); setF((x) => ({ ...x, title: r.title, description: r.description })); } catch (x) { setMsg(errMsg(x)); } finally { setDrafting(false); } }
  async function submit(e: FormEvent) {
    e.preventDefault(); setMsg(""); setErrors({});
    try { await api.post("/marketplace/listings/", f); onDone(); }
    catch (x) { if (x instanceof ApiError) { if (x.code === "not_eligible") setBlockers((x.details.reasons as string[]) ?? []); else setErrors(x.fieldErrors); setMsg(x.code === "validation_error" ? "Please correct the highlighted fields." : x.message); } else setMsg("We couldn't reach HAKIO."); }
  }
  return (
    <Card title="New listing" description="Listings are created as drafts. Publish when you're ready.">
      <form onSubmit={submit} noValidate className="space-y-4">
        {msg && <Alert kind="error">{msg}</Alert>}
        <SelectField label="Product" value={f.product_id} onChange={(e) => pick(e.target.value)} error={errors.product_id} placeholder="Choose one of your products" options={products.map((p) => ({ value: p.id, label: `${p.brand} ${p.model} (${p.hakio_id})` }))} />
        {blockers.length > 0 && <Alert kind="warning" title="This product can't be listed right now"><ul className="list-disc pl-5">{blockers.map((b) => <li key={b}>{why(b)}</li>)}</ul></Alert>}
        {ai?.features?.listing_draft && f.product_id && <div className="rounded-lg border border-line bg-navy-50 p-3 text-sm"><Button type="button" variant="secondary" loading={drafting} onClick={draft}>{t("Draft with AI")}</Button><p className="mt-1 text-xs text-muted">{t("AI writes a draft from your product's details. It never claims the device is genuine or verified. Check everything before publishing.")}</p></div>}
        <TextField label={t("Title")} value={f.title} onChange={set("title")} error={errors.title} />
        <TextField label="Description" value={f.description} onChange={set("description")} error={errors.description} hint="Condition details, what's included. At least 20 characters." />
        <div className="grid gap-4 sm:grid-cols-4"><TextField label="Price" inputMode="decimal" value={f.price} onChange={set("price")} error={errors.price} /><SelectField label="Currency" value={f.currency} onChange={set("currency")} options={["KES", "USD", "EUR", "GBP", "UGX", "TZS", "NGN", "ZAR"].map((c) => ({ value: c, label: c }))} error={errors.currency} />
          <SelectField label="Country" value={f.country} onChange={set("country")} options={meta.countries.map((c) => ({ value: c.code, label: c.name }))} error={errors.country} /><TextField label="City" optional value={f.city} onChange={set("city")} /></div>
        <Button type="submit">Save draft</Button>
      </form>
    </Card>
  );
}

function MyListing({ l, reload }: { l: Listing; reload: () => void }) {
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const act = async (a: string) => { setMsg(null); try { await api.post(`/marketplace/listings/${l.id}/${a}/`); reload(); } catch (x) { setMsg({ kind: "error", text: x instanceof ApiError && x.code === "not_eligible" ? ((x.details.reasons as string[]) ?? []).map(why).join(" ") : errMsg(x) }); } };
  const photo = async (file?: File | null) => { if (!file) return; const form = new FormData(); form.append("image", file); try { await api.postForm(`/marketplace/listings/${l.id}/photos/`, form); reload(); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  return (
    <li className="rounded-xl border border-line bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2"><div><Link to={`/marketplace/${l.id}`} className="font-bold text-navy-900 underline-offset-2 hover:underline">{l.title}</Link><p className="text-sm text-muted">{money(l.price, l.currency)} · {l.photos.length} photo(s)</p></div><StatusBadge status={l.status === "ACTIVE" ? "ACTIVE" : l.status === "SUSPENDED" ? "SUSPENDED" : l.status === "SOLD" ? "VERIFIED" : "NOT_STARTED"} /></div>
      {l.status === "SUSPENDED" && <p className="mt-2 text-sm text-amber-800">Suspended: {l.suspended_reason === "moderation" ? "removed by a moderator." : "the product's security status needs review. Republish once it's resolved."}</p>}
      {msg && <div className="mt-2"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {["DRAFT", "WITHDRAWN", "SUSPENDED"].includes(l.status) && l.suspended_reason !== "moderation" && <Button onClick={() => act("publish")}>Publish</Button>}
        {["ACTIVE", "DRAFT", "SUSPENDED"].includes(l.status) && <Button variant="secondary" onClick={() => act("withdraw")}>Withdraw</Button>}
        {["DRAFT", "ACTIVE"].includes(l.status) && <label className="cursor-pointer rounded-lg border border-line px-3 py-2 text-sm font-semibold text-navy-900 hover:bg-navy-50">Add photo<input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => photo(e.target.files?.[0])} /></label>}
      </div>
    </li>
  );
}

export default function Sell() {
  const [params] = useSearchParams();
  const profile = useFetch<{ exists: boolean; display_name: string }>("/marketplace/seller-profile/");
  const listings = useFetch<Listing[]>("/marketplace/listings/");
  const products = useFetch<ProductSummary[]>("/products/");
  const [adding, setAdding] = useState(!!params.get("product"));
  if (profile.loading) return <Spinner />;
  return (
    <>
      <PageHeader title="Sell">List a registered product. Buyers see its four separate status checks, never a single "verified" badge.</PageHeader>
      <div className="space-y-4">
        {!profile.data?.exists ? <SellerProfile onDone={profile.reload} /> : (
          <>
            {adding ? <NewListing products={products.data ?? []} preset={params.get("product") ?? ""} onDone={() => { setAdding(false); listings.reload(); }} /> : <div className="flex justify-end"><Button onClick={() => setAdding(true)}>New listing</Button></div>}
            {listings.loading ? <Spinner /> : !listings.data?.length ? <EmptyState title="No listings yet">Register a product, then create a listing for it.</EmptyState> : <ul className="space-y-3">{listings.data.map((l) => <MyListing key={l.id} l={l} reload={listings.reload} />)}</ul>}
          </>)}
      </div>
    </>
  );
}
