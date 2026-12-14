import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, EmptyState, PageHeader, SelectField, Spinner, StatusBadge, TextField } from "../components/ui";
import { useMeta } from "../hooks/useMeta";
import { errMsg, useFetch } from "../hooks/useFetch";
import { ApiError, api } from "../services/api";
import type { Listing, ProductSummary } from "../types";
import { money } from "./Marketplace";
import { useT, tr, tt } from "../i18n";
import { useAIStatus } from "../components/AIBits";


const PHONE_FIELDS = [
  ["Core information", [["year","Release year"],["color","Colour"],["operating_system","Operating system"],["os_version","OS version"]]],
  ["Display", [["screen_size","Screen size (inches)"],["display_type","Display technology"],["resolution","Resolution"],["refresh_rate","Refresh rate (Hz)"],["screen_protection","Screen protection"],["peak_brightness","Peak brightness (nits)"]]],
  ["Performance and storage", [["chipset","Processor / chipset"],["cpu_cores","CPU cores"],["gpu","GPU"],["ram_gb","RAM (GB)"],["storage_gb","Internal storage (GB)"],["expandable_storage","Expandable storage?"],["max_storage_gb","Maximum expandable storage (GB)"]]],
  ["Cameras", [["rear_camera","Rear camera details"],["rear_camera_count","Number of rear cameras"],["front_camera","Front camera details"],["video_recording","Video recording"],["ois","Optical image stabilisation?"],["flash","Flash?" ]]],
  ["Battery and charging", [["battery_mah","Battery capacity (mAh)"],["wired_charging_w","Wired charging speed (W)"],["wireless_charging","Wireless charging?"],["reverse_wireless_charging","Reverse wireless charging?"],["battery_health","Battery health (%)"],["charging_port","Charging port"]]],
  ["Network and connectivity", [["sim","SIM configuration"],["network","2G / 3G / 4G / 5G support"],["wifi","Wi-Fi standard"],["bluetooth","Bluetooth version"],["nfc","NFC?"],["gps","GPS?"],["usb","USB connectivity"]]],
  ["Physical features", [["dimensions","Dimensions"],["weight_g","Weight (g)"],["fingerprint","Fingerprint sensor"],["face_unlock","Face recognition"],["ip_rating","Water/dust resistance rating"],["headphone_jack","Headphone jack?"],["speakers","Speakers"]]],
  ["Warranty and included items", [["warranty","Warranty status"],["warranty_remaining","Warranty remaining"],["box_included","Original box included?"],["charger_included","Original charger included?"],["accessories","Other accessories"],["proof_of_purchase","Proof of purchase available?"],["known_faults","Known faults"],["repairs","Repairs or replaced parts"]]],
] as const;
const LAPTOP_FIELDS = [
  ["Core information", [["year","Release year"],["color","Colour"],["laptop_type","Laptop type"],["operating_system","Operating system"],["os_version","OS version"]]],
  ["Processor", [["processor_brand","Processor brand"],["processor_family","Processor family"],["processor_model","Exact processor model"],["processor_generation","Generation"],["cpu_cores","CPU cores"],["cpu_threads","CPU threads"],["max_clock_ghz","Maximum clock speed (GHz)"]]],
  ["Memory and storage", [["ram_gb","Installed RAM (GB)"],["ram_type","RAM type"],["ram_speed","RAM speed"],["ram_slots","RAM slots"],["max_ram_gb","Maximum supported RAM (GB)"],["ram_upgradeable","RAM upgradeable?"],["storage_gb","Storage capacity (GB)"],["storage_type","Storage type (SSD / HDD / NVMe)"],["storage_slots","Storage slots"],["storage_expansion","Storage expansion support"]]],
  ["Graphics", [["graphics_type","Integrated or dedicated graphics"],["gpu_brand","GPU brand"],["gpu_model","Exact GPU model"],["vram_gb","Dedicated graphics memory (GB)"]]],
  ["Display", [["screen_size","Screen size (inches)"],["resolution","Resolution"],["display_type","Display technology"],["refresh_rate","Refresh rate (Hz)"],["touchscreen","Touchscreen?"],["brightness_nits","Brightness (nits)"],["screen_finish","Matte or glossy"]]],
  ["Battery and power", [["battery_wh","Battery capacity (Wh)"],["battery_life","Estimated battery life"],["battery_health","Battery health (%)"],["charger_w","Charger wattage (W)"],["charging_port","Charging port"]]],
  ["Ports and connectivity", [["usb_a","USB-A ports"],["usb_c","USB-C ports"],["thunderbolt","Thunderbolt?"],["hdmi","HDMI?"],["ethernet","Ethernet?"],["audio_jack","Audio jack?"],["card_reader","SD / microSD card reader"],["wifi","Wi-Fi standard"],["bluetooth","Bluetooth version"]]],
  ["Design and features", [["weight_kg","Weight (kg)"],["dimensions","Dimensions"],["keyboard","Keyboard layout / backlight"],["webcam","Webcam resolution"],["microphone","Microphone"],["speakers","Speaker configuration"],["fingerprint","Fingerprint reader"],["face_unlock","Face recognition"],["build_material","Build material"]]],
  ["Warranty and included items", [["warranty","Warranty status"],["warranty_remaining","Warranty remaining"],["charger_included","Original charger included?"],["box_included","Original box included?"],["accessories","Other accessories"],["proof_of_purchase","Proof of purchase available?"],["known_faults","Known faults"],["repairs","Repairs or replaced parts"]]],
] as const;

type SpecField = readonly [string, string];
type SpecGroup = readonly [string, readonly SpecField[]][];
function specLabels(category: string) {
  const groups = (category === "SMARTPHONE" ? PHONE_FIELDS : LAPTOP_FIELDS) as unknown as SpecGroup;
  return Object.fromEntries(groups.flatMap(([, fields]) => fields.map(([key, label]) => [key, label])));
}
function SpecificationEditor({ category, value, onChange }: { category: string; value: Record<string, string>; onChange: (v: Record<string, string>) => void }) { const t = useT();
  const groups = (category === "SMARTPHONE" ? PHONE_FIELDS : LAPTOP_FIELDS) as unknown as SpecGroup;
  return <details className="rounded-xl border border-line bg-slate-50 p-4">
    <summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-bold text-navy-900">
      <span>{t("Device specifications")} <span className="ml-2 text-xs font-normal text-muted">{t("Optional · click to add details")}</span></span>
      <span aria-hidden="true" className="text-lg text-navy-700">＋</span>
    </summary>
    <div className="mt-3 border-t border-line pt-3">
      <p className="mb-4 text-xs text-muted">{t("Fill in what you know. Leave unknown details blank; never guess. Buyers will see these as seller-provided information.")}</p>
      <div className="space-y-2">
        {groups.map(([group, fields]) => <details key={group} className="rounded-lg border border-line bg-white p-3">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-sm font-semibold text-navy-800">
            <span>{group}</span><span className="text-xs font-normal text-muted">{fields.filter(([key]) => Boolean(value[key]?.trim())).length}/{fields.length} {t("filled")}</span>
          </summary>
          <div className="mt-3 grid gap-3 border-t border-line pt-3 sm:grid-cols-2">
            {fields.map(([key, label]) => <TextField key={key} label={label} optional value={value[key] ?? ""} onChange={(e) => onChange({ ...value, [key]: e.target.value })} />)}
          </div>
        </details>)}
      </div>
    </div>
  </details>;
}

const REASONS: Record<string, string> = {
  no_seller_profile: tt("Create your seller profile first."), not_current_owner: tt("You aren't the current owner."), account_not_active: tt("Your account isn't active."),
  open_identity_conflict: tt("Someone else has claimed this device's identifier; HAKIO is reviewing."), identity_rejected: tt("This product's identity was rejected on review."),
  identity_not_verified: tt("This marketplace requires HAKIO-verified identity."), transfer_pending: tt("A transfer is pending for this product."), already_listed: tt("It's already listed."),
  ownership_not_verified: tt("Staff must verify your purchase or ownership evidence before this product can be listed or transferred."),
  order_in_progress: tt("An order is in progress."),
};
const why = (r: string) => (REASONS[r] ? tr(REASONS[r]) : null) ?? (r.startsWith("security_status_") ? tr("Its security status is unresolved, so it can't be sold right now.") : r);

function SellerProfile({ onDone }: { onDone: () => void }) { const t = useT();
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const go = async (e: FormEvent) => { e.preventDefault(); setErr(""); try { await api.post("/marketplace/seller-profile/", { display_name: name }); onDone(); } catch (x) { setErr(x instanceof ApiError && x.fieldErrors.display_name ? x.fieldErrors.display_name : errMsg(x)); } };
  return <Card title={t("Become a seller")} description={t("Choose the name buyers see. Your email and phone are never shown.")}><form onSubmit={go} className="max-w-sm space-y-3">{err && <Alert kind="error">{err}</Alert>}<TextField label={t("Display name")} value={name} onChange={(e) => setName(e.target.value)} /><Button type="submit">{t("Create seller profile")}</Button></form></Card>;
}

function NewListing({ products, preset, onDone }: { products: ProductSummary[]; preset: string; onDone: () => void }) {
  const t = useT();
  const ai = useAIStatus();
  const [drafting, setDrafting] = useState(false);
  const { meta } = useMeta();
  const [f, setF] = useState({ product_id: preset, title: "", description: "", price: "", currency: "KES", country: "KE", city: "", payout_phone: "" });
  const [specs, setSpecs] = useState<Record<string, string>>({});
  const [specSuggestions, setSpecSuggestions] = useState<Record<string, string> | null>(null);
  const [specSuggestionNote, setSpecSuggestionNote] = useState("");
  const [specSuggestionError, setSpecSuggestionError] = useState("");
  const [suggestingSpecs, setSuggestingSpecs] = useState(false);
  const selectedProduct = products.find((p) => p.id === f.product_id);
  useEffect(() => { if (selectedProduct) setSpecs((old) => ({ ...selectedProduct.attributes, ...old } as Record<string, string>)); }, [selectedProduct?.id]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [blockers, setBlockers] = useState<string[]>([]);
  const [msg, setMsg] = useState("");
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  async function suggestSpecs() {
    if (!f.product_id || suggestingSpecs) return;
    setSuggestingSpecs(true); setSpecSuggestionError(""); setSpecSuggestions(null);
    try {
      const result = await api.post<{ suggestions: Record<string, string>; note: string }>("/ai/spec-suggestions/", { product_id: f.product_id });
      setSpecSuggestions(result.suggestions); setSpecSuggestionNote(result.note);
    } catch (x) { setSpecSuggestionError(errMsg(x)); }
    finally { setSuggestingSpecs(false); }
  }
  function applySuggestion(key: string) {
    if (!specSuggestions) return;
    setSpecs((current) => ({ ...current, [key]: specSuggestions[key] }));
    setSpecSuggestions((current) => { if (!current) return current; const next = { ...current }; delete next[key]; return next; });
  }
  function applyBlankSuggestions() {
    if (!specSuggestions) return;
    const blank = Object.fromEntries(Object.entries(specSuggestions).filter(([key]) => !specs[key]?.trim()));
    setSpecs((current) => ({ ...current, ...blank }));
    setSpecSuggestions((current) => current ? Object.fromEntries(Object.entries(current).filter(([key]) => specs[key]?.trim())) : current);
  }
  const pick = async (id: string) => { setF({ ...f, product_id: id }); const chosen = products.find((p) => p.id === id); setSpecs(Object.fromEntries(Object.entries(chosen?.attributes ?? {}).map(([k,v]) => [k, String(v)]))); setSpecSuggestions(null); setSpecSuggestionError(""); setBlockers([]); if (id) try { const r = await api.get(`/marketplace/products/${id}/eligibility/`); setBlockers(r.reasons.filter((x: string) => x !== "already_listed")); } catch { /* shown on submit */ } };
  async function draft() { setDrafting(true); setMsg(""); try { const r = await api.post("/ai/listing-draft/", { product_id: f.product_id }); setF((x) => ({ ...x, title: r.title, description: r.description })); } catch (x) { setMsg(errMsg(x)); } finally { setDrafting(false); } }
  async function submit(e: FormEvent) {
    e.preventDefault(); setMsg(""); setErrors({});
    try { await api.post("/marketplace/listings/", { ...f, attributes: specs }); onDone(); }
    catch (x) { if (x instanceof ApiError) { if (x.code === "not_eligible") setBlockers((x.details.reasons as string[]) ?? []); else setErrors(x.fieldErrors); setMsg(x.code === "validation_error" ? tr("Please correct the highlighted fields.") : x.message); } else setMsg(tr("We couldn't reach HAKIO.")); }
  }
  return (
    <Card title={t("New listing")} description={t("Listings are created as drafts. Publish when you're ready.")}>
      <form onSubmit={submit} noValidate className="space-y-4">
        {msg && <Alert kind="error">{msg}</Alert>}
        <SelectField label={t("Product")} value={f.product_id} onChange={(e) => pick(e.target.value)} error={errors.product_id} placeholder={t("Choose one of your products")} options={products.map((p) => ({ value: p.id, label: `${p.brand} ${p.model} (${p.hakio_id})` }))} />
        {blockers.length > 0 && <Alert kind="warning" title={t("This product can't be listed right now")}><ul className="list-disc pl-5">{blockers.map((b) => <li key={b}>{why(b)}</li>)}</ul></Alert>}
        {ai?.features?.listing_draft && f.product_id && <div className="rounded-lg border border-line bg-navy-50 p-3 text-sm"><Button type="button" variant="secondary" loading={drafting} onClick={draft}>{t("Draft with AI")}</Button><p className="mt-1 text-xs text-muted">{t("AI writes a draft from your product's details. It never claims the device is genuine or verified. Check everything before publishing.")}</p></div>}
        <TextField label={t("Title")} value={f.title} onChange={set("title")} error={errors.title} />
        <TextField label={t("Description")} value={f.description} onChange={set("description")} error={errors.description} hint={t("Condition details, what's included. At least 20 characters.")} />
        {selectedProduct && <div className="space-y-3">
          {ai?.configured && <div className="rounded-xl border border-line bg-slate-50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div><p className="text-sm font-semibold text-navy-900">{t("AI spec suggestions")}</p><p className="mt-1 text-xs text-muted">{t("Review every suggestion for the exact model and variant. Nothing is added until you choose to use it.")}</p></div>
              <Button type="button" variant="secondary" loading={suggestingSpecs} onClick={suggestSpecs}>{t("Suggest specs")}</Button>
            </div>
            {specSuggestionError && <div className="mt-3"><Alert kind="error">{specSuggestionError}</Alert></div>}
            {specSuggestions && <div className="mt-3 space-y-3">
              <p className="text-xs text-amber-800">{t(specSuggestionNote)}</p>
              {Object.keys(specSuggestions).length === 0 ? <p className="text-sm text-muted">{t("No additional confident suggestions were returned. You can still enter your own specs below.")}</p> : <>
                <div className="flex flex-wrap items-center justify-between gap-2"><p className="text-xs font-semibold text-navy-800">{t("Suggestions for your review")}</p><Button type="button" variant="ghost" onClick={applyBlankSuggestions}>{t("Use suggestions in blank fields")}</Button></div>
                <ul className="space-y-2">{Object.entries(specSuggestions).map(([key, value]) => <li key={key} className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-white px-3 py-2 text-sm">
                  <span><span className="font-semibold">{t(specLabels(selectedProduct.category)[key] ?? key)}:</span> {value}</span><Button type="button" variant="secondary" onClick={() => applySuggestion(key)}>{t("Use suggestion")}</Button>
                </li>)}</ul>
              </>}
            </div>}
          </div>}
          <SpecificationEditor category={selectedProduct.category} value={specs} onChange={setSpecs} />
        </div>}
        <div className="grid gap-4 sm:grid-cols-4"><TextField label={t("Price")} inputMode="decimal" value={f.price} onChange={set("price")} error={errors.price} /><SelectField label={t("Currency")} value={f.currency} onChange={set("currency")} options={["KES", "USD", "EUR", "GBP", "UGX", "TZS", "NGN", "ZAR"].map((c) => ({ value: c, label: c }))} error={errors.currency} />
          <SelectField label={t("Country")} value={f.country} onChange={set("country")} options={meta.countries.map((c) => ({ value: c.code, label: c.name }))} error={errors.country} /><TextField label={t("City")} optional value={f.city} onChange={set("city")} /></div>
        <TextField label={t("Seller M-Pesa payout number")} type="tel" inputMode="tel" required value={f.payout_phone} onChange={set("payout_phone")} error={errors.payout_phone} hint={t("Enter the seller's M-Pesa number. It is private and used only for sale payouts.")} />
        <Button type="submit">{t("Save draft")}</Button>
      </form>
    </Card>
  );
}

function MyListing({ l, reload }: { l: Listing; reload: () => void }) { const t = useT();
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [editingSpecs, setEditingSpecs] = useState(false);
  const [specs, setSpecs] = useState<Record<string, string>>(Object.fromEntries(Object.entries(l.attributes ?? {}).map(([k,v]) => [k, String(v)])));
  const saveSpecs = async () => { try { await api.patch(`/marketplace/listings/${l.id}/edit/`, { attributes: specs }); setEditingSpecs(false); reload(); setMsg({ kind: "success", text: tr("Specifications saved.") }); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  const act = async (a: string) => { setMsg(null); try { await api.post(`/marketplace/listings/${l.id}/${a}/`); reload(); } catch (x) { setMsg({ kind: "error", text: x instanceof ApiError && x.code === "not_eligible" ? ((x.details.reasons as string[]) ?? []).map(why).join(" ") : errMsg(x) }); } };
  const photo = async (file?: File | null) => { if (!file) return; const form = new FormData(); form.append("image", file); try { await api.postForm(`/marketplace/listings/${l.id}/photos/`, form); reload(); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  return (
    <li className="rounded-xl border border-line bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2"><div><Link to={`/marketplace/${l.id}`} className="font-bold text-navy-900 underline-offset-2 hover:underline">{l.title}</Link><p className="text-sm text-muted">{money(l.price, l.currency)} · {l.photos.length} {t("photo(s)")}</p></div><StatusBadge status={l.status === "ACTIVE" ? "ACTIVE" : l.status === "SUSPENDED" ? "SUSPENDED" : l.status === "SOLD" ? "VERIFIED" : "NOT_STARTED"} /></div>
      {l.ownership_verification_required && <div className="mt-3"><Alert kind="warning">{t("Buyers cannot purchase this listing until HAKIO staff verify ownership evidence.")} {l.product_id && <Link to={`/app/products/${l.product_id}`} className="font-semibold underline">{t("Open product evidence")}</Link>}</Alert></div>}
      {l.status === "SUSPENDED" && <p className="mt-2 text-sm text-amber-800">{t("Suspended:")} {l.suspended_reason === "moderation" ? "removed by a moderator." : "the product's security status needs review. Republish once it's resolved."}</p>}
      {msg && <div className="mt-2"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      {editingSpecs && <div className="mt-4"><SpecificationEditor category={l.category} value={specs} onChange={setSpecs} /><div className="mt-3 flex gap-2"><Button onClick={saveSpecs}>{t("Save specifications")}</Button><Button variant="secondary" onClick={() => setEditingSpecs(false)}>{t("Cancel")}</Button></div></div>}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {["DRAFT", "WITHDRAWN", "SUSPENDED"].includes(l.status) && l.suspended_reason !== "moderation" && <Button onClick={() => act("publish")}>{t("Publish")}</Button>}
        {["ACTIVE", "DRAFT", "SUSPENDED"].includes(l.status) && <Button variant="secondary" onClick={() => act("withdraw")}>{t("Withdraw")}</Button>}
        {["DRAFT", "ACTIVE", "WITHDRAWN"].includes(l.status) && <Button variant="secondary" onClick={() => setEditingSpecs(!editingSpecs)}>{editingSpecs ? tr("Hide specifications") : "Add / edit specifications"}</Button>}
        {["DRAFT", "ACTIVE"].includes(l.status) && <label className="cursor-pointer rounded-lg border border-line px-3 py-2 text-sm font-semibold text-navy-900 hover:bg-navy-50">{t("Add photo")}<input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => photo(e.target.files?.[0])} /></label>}
      </div>
    </li>
  );
}

export default function Sell() { const t = useT();
  const [params] = useSearchParams();
  const profile = useFetch<{ exists: boolean; display_name: string }>("/marketplace/seller-profile/");
  const listings = useFetch<Listing[]>("/marketplace/listings/");
  const products = useFetch<ProductSummary[]>("/products/");
  const [adding, setAdding] = useState(!!params.get("product"));
  if (profile.loading) return <Spinner />;
  return (
    <>
      <PageHeader title={t("Sell")}>{t("List a registered product. Buyers see its four separate status checks, never a single \"verified\" badge.")}</PageHeader>
      <div className="space-y-4">
        {!profile.data?.exists ? <SellerProfile onDone={profile.reload} /> : (
          <>
            {adding ? <NewListing products={products.data ?? []} preset={params.get("product") ?? ""} onDone={() => { setAdding(false); listings.reload(); }} /> : <div className="flex justify-end"><Button onClick={() => setAdding(true)}>{t("New listing")}</Button></div>}
            {listings.loading ? <Spinner /> : !listings.data?.length ? <EmptyState title={t("No listings yet")}>{t("Register a product, then create a listing for it.")}</EmptyState> : <ul className="space-y-3">{listings.data.map((l) => <MyListing key={l.id} l={l} reload={listings.reload} />)}</ul>}
          </>)}
      </div>
    </>
  );
}
