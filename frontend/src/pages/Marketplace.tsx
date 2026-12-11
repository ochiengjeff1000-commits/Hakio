import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { StatusGrid } from "../components/Statuses";
import { Alert, Button, Card, EmptyState, SelectField, Spinner, TextField, StatusBadge } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { errMsg, useFetch } from "../hooks/useFetch";
import { useMeta } from "../hooks/useMeta";
import { api } from "../services/api";
import type { Listing } from "../types";
import { useT, tr } from "../i18n";
import { AISearch, useAIStatus } from "../components/AIBits";

export const money = (p: string, c: string) => `${c} ${Number(p).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;

export function ListingCard({ l }: { l: Listing }) {
  const fallback = l.category === "SMARTPHONE"
    ? "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?auto=format&fit=crop&w=900&q=82"
    : "https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=900&q=82";
  return (
    <Link to={`/marketplace/${l.id}`} className="group block overflow-hidden rounded-2xl border border-line bg-white transition-all hover:-translate-y-1 hover:shadow-xl">
      <div className="relative h-52 overflow-hidden bg-[#edf2ec]"> <img src={l.photos[0] || fallback} alt={`${l.brand} ${l.model}`} className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105" loading="lazy" />
        <span className="absolute left-3 top-3 rounded-full border border-white/70 bg-white/90 px-3 py-1 text-[10px] font-extrabold uppercase tracking-wider text-navy-900">{l.category === "SMARTPHONE" ? tr("Smartphone") : tr("Laptop")}</span>
      </div>
      <div className="p-4"><p className="font-bold text-navy-900">{l.title}</p><p className="mt-1 text-xl font-extrabold tracking-tight text-navy-900">{money(l.price, l.currency)}</p>
        <p className="mt-1 mb-3 text-xs text-muted">{l.brand} {l.model} · {l.condition.replace("_", " ").toLowerCase()} · {l.city || l.country}</p><StatusGrid s={l.statuses} compact /></div>
    </Link>
  );
}

export function Browse() {
  const t = useT();
  const ai = useAIStatus();
  const { meta } = useMeta();
  const [f, setF] = useState({ q: "", category: "", country: "", condition: "", max_price: "", sort: "" });
  const [applied, setApplied] = useState("");
  const { data, loading, error } = useFetch<{ total: number; results: Listing[] }>(`/marketplace/browse/?${applied}`);
  const apply = (e: FormEvent) => { e.preventDefault(); setApplied(new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString()); };
  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-8">
      <section className="relative mb-7 overflow-hidden rounded-3xl bg-navy-900 px-6 py-9 text-white sm:px-10 sm:py-12">
        <img src="https://images.unsplash.com/photo-1498049794561-7780e7231661?auto=format&fit=crop&w=1500&q=82" alt={t("Consumer electronics")} className="absolute inset-0 h-full w-full object-cover opacity-25" />
        <div className="relative max-w-2xl"><p className="text-[10px] font-extrabold uppercase tracking-[.2em] text-emerald-200">{t("HAKIO Marketplace")}</p><h1 className="mt-3 text-3xl font-extrabold tracking-tight text-white sm:text-4xl">{t("Find your next device with more context.")}</h1><p className="mt-3 max-w-xl text-sm leading-7 text-white/75">{t("Every listing is tied to a HAKIO product identity. Products with an open security notice aren't shown.")}</p></div>
      </section>
      {ai?.features?.search && <AISearch onFilters={(x) => { setF({ ...f, ...x }); setApplied(new URLSearchParams(Object.entries({ ...f, ...x }).filter(([, v]) => v)).toString()); }} />}
      <form onSubmit={apply} className="mt-5 grid gap-3 rounded-2xl border border-line bg-white p-5 shadow-sm sm:grid-cols-3 lg:grid-cols-6">
        <TextField label={t("Search")} value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
        <SelectField label={t("Type")} value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} options={[{ value: "", label: t("All") }, { value: "LAPTOP", label: t("Laptops") }, { value: "SMARTPHONE", label: t("Smartphones") }]} />
        <SelectField label={t("Country")} value={f.country} onChange={(e) => setF({ ...f, country: e.target.value })} placeholder={t("Anywhere")} options={meta.countries.map((c) => ({ value: c.code, label: c.name }))} />
        <SelectField label={t("Condition")} value={f.condition} onChange={(e) => setF({ ...f, condition: e.target.value })} options={[{ value: "", label: t("Any") }, ...["NEW", "LIKE_NEW", "GOOD", "FAIR", "POOR"].map((v) => ({ value: v, label: v.replace("_", " ").toLowerCase() }))]} />
        <TextField label={t("Max price")} inputMode="decimal" value={f.max_price} onChange={(e) => setF({ ...f, max_price: e.target.value })} />
        <div className="flex items-end"><Button type="submit" full>{t("Search")}</Button></div>
      </form>
      <div className="mt-6">
        {loading ? <Spinner /> : error ? <Alert kind="error">{error.message}</Alert> : !data?.results.length ? <EmptyState title={t("No listings match")}>{t("Try widening your filters.")}</EmptyState> : (
          <><p className="mb-3 text-sm text-muted">{t("{n} listings", { n: data.total })}</p><div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{data.results.map((l) => <ListingCard key={l.id} l={l} />)}</div></>)}
      </div>
    </div>
  );
}

export function ListingPage() {
  const t = useT();
  const { id = "" } = useParams();
  const { user } = useAuth();
  const nav = useNavigate();
  const { data: l, loading, error } = useFetch<Listing>(`/marketplace/listings/${id}/`);
  const [offer, setOffer] = useState({ amount: "", message: "" });
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  if (loading) return <div className="grid place-items-center py-24"><Spinner /></div>;
  if (error || !l) return <div className="mx-auto max-w-xl px-4 py-12"><Alert kind="warning">{t("This listing isn't available.")}</Alert></div>;
  const needLogin = () => nav("/login", { state: { from: `/marketplace/${id}` } });
  const run = async (fn: () => Promise<void>) => { if (!user) return needLogin(); setBusy(true); setMsg(null); try { await fn(); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } finally { setBusy(false); } };
  const buy = () => run(async () => { await api.post(`/marketplace/listings/${id}/buy/`); nav("/app/orders"); });
  const sendOffer = (e: FormEvent) => { e.preventDefault(); return run(async () => { await api.post(`/marketplace/listings/${id}/offers/`, offer); setMsg({ kind: "success", text: tr("Offer sent. The seller will respond in your Orders page.") }); }); };
  const chat = () => run(async () => { const c = await api.post(`/marketplace/conversations/`, { listing_id: id }); nav(`/app/messages?c=${c.id}`); });
  const report = () => run(async () => { const reason = window.prompt("What's wrong with this listing?"); if (reason) { await api.post(`/marketplace/listings/${id}/report/`, { reason }); setMsg({ kind: "success", text: "Thanks, a moderator will review it." }); } });
  const available = l.status === "ACTIVE" && !l.is_mine;
  return (
    <div className="mx-auto max-w-7xl space-y-4 px-4 py-8 sm:px-8">
      <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <div>
          <div className="grid gap-2 sm:grid-cols-2">{l.photos.length ? l.photos.map((p) => <img key={p} src={p} alt="" className="h-48 w-full rounded-xl object-cover" />) : <div className="grid h-48 place-items-center rounded-xl bg-navy-50 text-sm text-muted sm:col-span-2">{t("No photos yet")}</div>}</div>
          <h1 className="mt-4 text-2xl font-extrabold text-navy-900">{l.title}</h1>
          <p className="mt-2 whitespace-pre-line text-sm text-ink">{l.description}</p>
          {l.specification_sections?.length ? <section className="mt-6 space-y-4"><div><h2 className="text-xl font-extrabold text-navy-900">{t("Device specifications")}</h2><p className="mt-1 text-xs text-muted">{t("Information supplied by the seller. HAKIO verification statuses are shown separately.")}</p></div>{l.specification_sections.map((section) => <div key={section.name} className="rounded-xl border border-line bg-white p-4"><h3 className="mb-3 font-bold text-navy-900">{section.name}</h3><dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">{section.items.map((item) => <div key={item.key} className="flex flex-col border-b border-line/70 pb-2"><dt className="text-xs text-muted">{item.label}</dt><dd className="mt-1 text-sm font-semibold text-ink">{String(item.value)}</dd></div>)}</dl></div>)}</section> : <div className="mt-5 rounded-xl border border-dashed border-line p-4 text-sm text-muted">{t("The seller has not provided detailed specifications for this device yet.")}</div>}
        </div>
        <div className="space-y-4">
          <Card><p className="text-3xl font-extrabold text-navy-900">{money(l.price, l.currency)}</p><p className="text-sm text-muted">{l.brand} {l.model} · {l.condition.replace("_", " ").toLowerCase()} · {l.city || l.country}</p>
            {l.status !== "ACTIVE" && <div className="mt-2"><StatusBadge status={l.status === "SOLD" ? "VERIFIED" : "PENDING"} /> <span className="text-xs text-muted">{l.status.toLowerCase()}</span></div>}
            {msg && <div className="mt-3"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
            {available && <div className="mt-4 space-y-3">
              <Button full loading={busy} onClick={buy}>{t("Buy at asking price")}</Button>
              <form onSubmit={sendOffer} className="space-y-2 border-t border-line pt-3"><TextField label={t("Make an offer ({currency})", { currency: l.currency })} inputMode="decimal" value={offer.amount} onChange={(e) => setOffer({ ...offer, amount: e.target.value })} /><TextField label={t("Message")} optional value={offer.message} onChange={(e) => setOffer({ ...offer, message: e.target.value })} /><Button type="submit" variant="secondary" full loading={busy}>{t("Send offer")}</Button></form>
              <Button variant="ghost" full onClick={chat}>{t("Message the seller")}</Button>
              <p className="text-xs text-muted">{t("You pay the seller directly. Ownership only moves after the seller reports handover and you confirm you've received the device and it matches the passport.")}</p></div>}
            {l.is_mine && <p className="mt-3 text-sm text-muted">{t("This is your listing.")} <Link to="/app/sell" className="font-semibold text-hakio-blue-dark underline">{t("Manage it")}</Link></p>}
          </Card>
          <Card title={t("Product checks")}><StatusGrid s={l.statuses} /><Link to={`/p/${l.hakio_id}`} className="mt-3 inline-block text-sm font-semibold text-hakio-blue-dark underline">{t("Open full passport")} ({l.hakio_id})</Link></Card>
          <Card title={t("Seller")}><p className="font-semibold text-navy-900">{l.seller.display_name}</p><p className="text-xs text-muted">@{l.seller.username} · {l.seller.rating.average ? `${l.seller.rating.average}/5 (${l.seller.rating.count})` : t("No reviews yet")}</p><Link to={`/sellers/${l.seller.username}`} className="text-sm font-semibold text-hakio-blue-dark underline">{t("Seller profile")}</Link>
            {!l.is_mine && <div className="mt-2"><button onClick={report} className="text-xs text-muted underline">{t("Report this listing")}</button></div>}</Card>
        </div>
      </div>
    </div>
  );
}

export function SellerPublic() { const t = useT();
  const { username = "" } = useParams();
  const { data, loading, error } = useFetch<{ display_name: string; bio: string; member_since: string; rating: { average: number | null; count: number }; completed_sales: number; reviews: { rating: number; comment: string; by: string; at: string }[] }>(`/marketplace/sellers/${username}/`);
  if (loading) return <div className="grid place-items-center py-24"><Spinner /></div>;
  if (error || !data) return <div className="mx-auto max-w-xl px-4 py-12"><Alert kind="warning">{t("Seller not found.")}</Alert></div>;
  return (
    <div className="mx-auto max-w-2xl space-y-4 px-4 py-8">
      <h1 className="text-2xl font-extrabold text-navy-900">{data.display_name}</h1>
      <p className="text-sm text-muted">@{username} {t("· member since")} {data.member_since} · {data.completed_sales} {t("completed sale")}{data.completed_sales === 1 ? "" : "s"} · {data.rating.average ? tr("{avg}/5 from {n} review(s)", { avg: data.rating.average, n: data.rating.count }) : "no reviews yet"}</p>
      {data.bio && <p className="text-sm">{data.bio}</p>}
      <Card title={t("Reviews")}>{data.reviews.length === 0 ? <p className="text-sm text-muted">{t("No reviews yet.")}</p> : <ul className="divide-y divide-line">{data.reviews.map((r, i) => <li key={i} className="py-2 text-sm"><b>{r.rating}/5</b> {r.comment}<span className="block text-xs text-muted">{t("by")} {r.by}</span></li>)}</ul>}</Card>
    </div>
  );
}
