import { useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, EmptyState, PageHeader, Spinner, StatusBadge, TextField, labelOf } from "../components/ui";
import { errMsg, useFetch } from "../hooks/useFetch";
import { api } from "../services/api";
import type { OrderT } from "../types";
import { money } from "./Marketplace";

interface OfferT { id: string; listing_id: string; title: string; amount: string; currency: string; message: string; status: string; buyer: string }

function OrderCard({ o, reload }: { o: OrderT; reload: () => void }) {
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [text, setText] = useState("");
  const [rating, setRating] = useState(5);
  const [panel, setPanel] = useState<"" | "dispute" | "review">("");
  const act = async (a: string, body: object = {}) => { setMsg(null); try { await api.post(`/marketplace/orders/${o.id}/${a}/`, body); setPanel(""); reload(); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  const buyer = o.role === "buyer";
  const next: Record<string, string> = buyer
    ? { AWAITING_PAYMENT: "Pay the seller as you agreed, then wait for them to confirm they've received it.", PAYMENT_CONFIRMED: "The seller has your payment. Arrange to collect the device.", HANDED_OVER: "The seller says they've handed it over. Check the device matches its HAKIO passport (HAKIO ID and last digits of the serial/IMEI), then confirm." }
    : { AWAITING_PAYMENT: "When you've received the buyer's payment, confirm it here.", PAYMENT_CONFIRMED: "Hand the device over, then report handover.", HANDED_OVER: "Waiting for the buyer to confirm they received it." };
  return (
    <li className="rounded-xl border border-line bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2"><div><Link to={`/marketplace/${o.listing_id}`} className="font-bold text-navy-900 hover:underline">{o.title}</Link><p className="text-sm text-muted">{money(o.price, o.currency)} · you are the {o.role} · {buyer ? `seller @${o.seller}` : `buyer @${o.buyer}`}</p><p className="font-mono text-xs text-muted">{o.hakio_id} · {o.serial_hint.map((s) => `${s.kind} ${s.masked}`).join(" · ")}</p></div>
        <StatusBadge status={o.status === "COMPLETED" ? "VERIFIED" : o.status === "CANCELLED" ? "REJECTED" : o.status === "DISPUTED" ? "UNDER_REVIEW" : "PENDING"} /></div>
      <p className="mt-1 text-xs font-semibold text-navy-900">{labelOf(o.status)}{o.status === "CANCELLED" && o.cancel_reason ? ` (${o.cancel_reason.replace(/_/g, " ")})` : ""}</p>
      {next[o.status] && <p className="mt-2 text-sm text-muted">{next[o.status]}</p>}
      {o.payment_mode === "PLATFORM" && o.status === "AWAITING_PAYMENT" && buyer && <div className="mt-2"><Alert kind="info">This order is paid through HAKIO's payment provider.</Alert></div>}
      {msg && <div className="mt-2"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <div className="mt-3 flex flex-wrap gap-2">
        {!buyer && o.status === "AWAITING_PAYMENT" && o.payment_mode === "DIRECT" && <Button onClick={() => act("confirm-payment")}>I've received the payment</Button>}
        {!buyer && o.status === "PAYMENT_CONFIRMED" && <Button onClick={() => act("report-handover")}>I've handed over the device</Button>}
        {buyer && o.status === "HANDED_OVER" && <Button onClick={() => act("confirm-receipt")}>I have the device. Transfer ownership to me</Button>}
        {["AWAITING_PAYMENT", "PAYMENT_CONFIRMED"].includes(o.status) && <Button variant="secondary" onClick={() => act("cancel")}>Cancel order</Button>}
        {["PAYMENT_CONFIRMED", "HANDED_OVER"].includes(o.status) && <Button variant="danger" onClick={() => setPanel("dispute")}>Open a dispute</Button>}
        {o.status === "COMPLETED" && !o.reviewed && <Button variant="secondary" onClick={() => setPanel("review")}>Leave a review</Button>}
      </div>
      {panel === "dispute" && <div className="mt-3 space-y-2 border-t border-line pt-3"><TextField label="What's wrong?" value={text} onChange={(e) => setText(e.target.value)} hint="At least 20 characters. A HAKIO moderator will review." /><Button variant="danger" onClick={() => act("dispute", { reason: text })}>Submit dispute</Button></div>}
      {panel === "review" && <div className="mt-3 space-y-2 border-t border-line pt-3"><label className="block text-sm font-semibold text-navy-900">Rating<select className="ml-2 rounded border border-line px-2 py-1" value={rating} onChange={(e) => setRating(Number(e.target.value))}>{[5, 4, 3, 2, 1].map((n) => <option key={n}>{n}</option>)}</select></label><TextField label="Comment" optional value={text} onChange={(e) => setText(e.target.value)} /><Button onClick={() => act("review", { rating, comment: text })}>Submit review</Button></div>}
    </li>
  );
}

export default function Orders() {
  const orders = useFetch<OrderT[]>("/marketplace/orders/");
  const mine = useFetch<OfferT[]>("/marketplace/offers/?as=buyer");
  const incoming = useFetch<OfferT[]>("/marketplace/offers/?as=seller");
  const [err, setErr] = useState("");
  const respond = async (id: string, a: string) => { try { await api.post(`/marketplace/offers/${id}/${a}/`); orders.reload(); mine.reload(); incoming.reload(); } catch (x) { setErr(errMsg(x)); } };
  const pendingIn = (incoming.data ?? []).filter((o) => o.status === "PENDING");
  const pendingOut = (mine.data ?? []).filter((o) => o.status === "PENDING");
  return (
    <>
      <PageHeader title="Orders and offers">You pay sellers directly. HAKIO tracks the handover and moves ownership only when both sides have confirmed.</PageHeader>
      <div className="space-y-4">
        {err && <Alert kind="error">{err}</Alert>}
        {pendingIn.length > 0 && <Card title="Offers on your listings"><ul className="divide-y divide-line">{pendingIn.map((o) => <li key={o.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"><span><b>{o.title}</b>: {money(o.amount, o.currency)} from @{o.buyer}{o.message && <span className="block text-xs text-muted">"{o.message}"</span>}</span><span className="flex gap-2"><Button onClick={() => respond(o.id, "accept")}>Accept</Button><Button variant="secondary" onClick={() => respond(o.id, "decline")}>Decline</Button></span></li>)}</ul></Card>}
        {pendingOut.length > 0 && <Card title="Your pending offers"><ul className="divide-y divide-line">{pendingOut.map((o) => <li key={o.id} className="flex items-center justify-between py-3 text-sm"><span>{o.title}: {money(o.amount, o.currency)}</span><Button variant="ghost" onClick={() => respond(o.id, "withdraw")}>Withdraw</Button></li>)}</ul></Card>}
        {orders.loading ? <Spinner /> : !orders.data?.length ? <EmptyState title="No orders yet" action={<Link to="/marketplace" className="font-semibold text-hakio-blue-dark underline">Browse the marketplace</Link>}>Orders appear here when you buy or sell.</EmptyState> : <ul className="space-y-3">{orders.data.map((o) => <OrderCard key={o.id} o={o} reload={orders.reload} />)}</ul>}
      </div>
    </>
  );
}
