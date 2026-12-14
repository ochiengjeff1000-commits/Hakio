import { useT, tr } from "../i18n";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Button, Card, EmptyState, PageHeader, Spinner, StatusBadge, TextField, labelOf } from "../components/ui";
import { errMsg, useFetch } from "../hooks/useFetch";
import { useInterval } from "../hooks/useInterval";
import { api, request } from "../services/api";
import type { OrderT } from "../types";
import { money } from "./Marketplace";

interface OfferT { id: string; listing_id: string; title: string; amount: string; currency: string; message: string; status: string; buyer: string }

function PayPanel({ o, reload }: { o: OrderT; reload: () => void }) {
  const t = useT();
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "success" | "error" | "info"; text: string } | null>(null);
  const [key] = useState(() => `order-${o.id}-${Date.now()}`);
  const upfront = o.payment_mode === "PLATFORM";
  const waiting = o.payment?.status === "PENDING";
  const choose = async (method: "DELIVERY" | "UPFRONT") => {
    setMsg(null);
    try { await api.post(`/marketplace/orders/${o.id}/payment-method/`, { method }); reload(); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); }
  };
  const pay = async () => {
    setBusy(true); setMsg(null);
    try {
      const r = await request<{ message?: string }>(`/payments/orders/${o.id}/pay/`, { method: "POST", body: { provider: "intasend", phone, return_url: window.location.origin }, headers: { "Idempotency-Key": key } });
      setMsg({ kind: "info", text: r.message || t("Check your phone and enter your M-Pesa PIN to approve the payment.") });
      reload();
    } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } finally { setBusy(false); }
  };
  const opt = (active: boolean) => `rounded-xl border p-3 text-left text-sm ${active ? "border-navy-900 bg-navy-50" : "border-line bg-white hover:bg-navy-50"}`;
  return (
    <div className="mt-3 space-y-3 border-t border-line pt-3">
      <p className="text-sm font-semibold text-navy-900">{t("How would you like to pay?")}</p>
      <div className="grid gap-2 sm:grid-cols-2">
        <button type="button" disabled={waiting} className={opt(!upfront)} aria-pressed={!upfront} onClick={() => choose("DELIVERY")}><span className="block font-bold text-navy-900">{t("Pay on delivery")}</span><span className="mt-0.5 block text-xs text-muted">{t("Pay the seller when you meet and receive the device. The seller confirms they were paid.")}</span></button>
        {o.upfront_available && <button type="button" disabled={waiting} className={opt(upfront)} aria-pressed={upfront} onClick={() => choose("UPFRONT")}><span className="block font-bold text-navy-900">{t("Pay now with M-Pesa")}</span><span className="mt-0.5 block text-xs text-muted">{t("Pay {amount} now. You get a prompt on your phone. The seller is paid to their saved M-Pesa number.", { amount: money(o.price, o.currency) })}</span></button>}
      </div>
      {upfront && !waiting && (
        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-[220px] flex-1"><TextField label={t("M-Pesa phone number")} type="tel" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} hint={t("Format 07XX XXX XXX or 2547XX XXX XXX.")} /></div>
          <Button onClick={pay} disabled={busy || phone.trim().length < 9}>{busy ? t("Sending prompt…") : t("Pay {amount}", { amount: money(o.price, o.currency) })}</Button>
        </div>
      )}
      {waiting && <Alert kind="info">{t("Waiting for your M-Pesa confirmation. Enter your PIN on the prompt we sent to your phone. This page updates by itself.")}</Alert>}
      {o.payment?.status === "FAILED" && upfront && <Alert kind="error">{t("The last payment attempt didn't go through. You can try again.")}</Alert>}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
    </div>
  );
}

function OrderCard({ o, reload }: { o: OrderT; reload: () => void }) { const t = useT();
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [text, setText] = useState("");
  const [rating, setRating] = useState(5);
  const [panel, setPanel] = useState<"" | "dispute" | "review">("");
  const act = async (a: string, body: object = {}) => { setMsg(null); try { await api.post(`/marketplace/orders/${o.id}/${a}/`, body); setPanel(""); reload(); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  const buyer = o.role === "buyer";
  const next: Record<string, string> = buyer
    ? { AWAITING_PAYMENT: tr("Choose how to pay below. Nothing moves until you confirm you have the device."), PAYMENT_CONFIRMED: tr("Payment is confirmed. Arrange to collect the device."), HANDED_OVER: tr("The seller says they've handed it over. Check the device matches its HAKIO passport (HAKIO ID and last digits of the serial/IMEI), then confirm.") }
    : { AWAITING_PAYMENT: o.payment_mode === "PLATFORM" ? tr("The buyer is paying now with M-Pesa. Your payout will be sent to the number saved on this listing.") : tr("The buyer will pay you on delivery. Once you've received the payment, confirm it here."), PAYMENT_CONFIRMED: tr("Hand the device over, then report handover."), HANDED_OVER: tr("Waiting for the buyer to confirm they received it.") };
  return (
    <li className="rounded-xl border border-line bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-2"><div><Link to={`/marketplace/${o.listing_id}`} className="font-bold text-navy-900 hover:underline">{o.title}</Link><p className="text-sm text-muted">{money(o.price, o.currency)} {t("· you are the")} {o.role} · {buyer ? `seller @${o.seller}` : `buyer @${o.buyer}`}</p><p className="font-mono text-xs text-muted">{o.hakio_id} · {o.serial_hint.map((s) => `${s.kind} ${s.masked}`).join(" · ")}</p></div>
        <StatusBadge status={o.status === "COMPLETED" ? "VERIFIED" : o.status === "CANCELLED" ? "REJECTED" : o.status === "DISPUTED" ? "UNDER_REVIEW" : "PENDING"} /></div>
      <p className="mt-1 text-xs font-semibold text-navy-900">{labelOf(o.status)}{o.status === "CANCELLED" && o.cancel_reason ? ` (${o.cancel_reason.replace(/_/g, " ")})` : ""}</p>
      {next[o.status] && <p className="mt-2 text-sm text-muted">{next[o.status]}</p>}
      {!buyer && o.payment?.status === "SUCCEEDED" && o.payment.seller_payout_status && <div className="mt-2"><Alert kind={o.payment.seller_payout_status === "PAID" ? "success" : o.payment.seller_payout_status === "FAILED" ? "error" : "info"}>{o.payment.seller_payout_status === "PAID" ? t("Your M-Pesa payout was sent.") : o.payment.seller_payout_status === "FAILED" ? t("Your M-Pesa payout needs support review.") : t("Your M-Pesa payout is processing.")}</Alert></div>}
      {buyer && o.status === "AWAITING_PAYMENT" && <PayPanel o={o} reload={reload} />}
      {msg && <div className="mt-2"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      <div className="mt-3 flex flex-wrap gap-2">
        {!buyer && o.status === "AWAITING_PAYMENT" && o.payment_mode === "DIRECT" && <Button onClick={() => act("confirm-payment")}>{t("I've received the payment")}</Button>}
        {!buyer && o.status === "PAYMENT_CONFIRMED" && <Button onClick={() => act("report-handover")}>{t("I've handed over the device")}</Button>}
        {buyer && o.status === "HANDED_OVER" && <Button onClick={() => act("confirm-receipt")}>{t("I have the device. Transfer ownership to me")}</Button>}
        {["AWAITING_PAYMENT", "PAYMENT_CONFIRMED"].includes(o.status) && <Button variant="secondary" onClick={() => act("cancel")}>{t("Cancel order")}</Button>}
        {["PAYMENT_CONFIRMED", "HANDED_OVER"].includes(o.status) && <Button variant="danger" onClick={() => setPanel("dispute")}>{t("Open a dispute")}</Button>}
        {o.status === "COMPLETED" && !o.reviewed && <Button variant="secondary" onClick={() => setPanel("review")}>{t("Leave a review")}</Button>}
      </div>
      {panel === "dispute" && <div className="mt-3 space-y-2 border-t border-line pt-3"><TextField label={t("What's wrong?")} value={text} onChange={(e) => setText(e.target.value)} hint={t("At least 20 characters. A HAKIO moderator will review.")} /><Button variant="danger" onClick={() => act("dispute", { reason: text })}>{t("Submit dispute")}</Button></div>}
      {panel === "review" && <div className="mt-3 space-y-2 border-t border-line pt-3"><label className="block text-sm font-semibold text-navy-900">{t("Rating")}<select className="ml-2 rounded border border-line px-2 py-1" value={rating} onChange={(e) => setRating(Number(e.target.value))}>{[5, 4, 3, 2, 1].map((n) => <option key={n}>{n}</option>)}</select></label><TextField label={t("Comment")} optional value={text} onChange={(e) => setText(e.target.value)} /><Button onClick={() => act("review", { rating, comment: text })}>{t("Submit review")}</Button></div>}
    </li>
  );
}

export default function Orders() { const t = useT();
  const orders = useFetch<OrderT[]>("/marketplace/orders/");
  const mine = useFetch<OfferT[]>("/marketplace/offers/?as=buyer");
  const incoming = useFetch<OfferT[]>("/marketplace/offers/?as=seller");
  const [err, setErr] = useState("");
  const respond = async (id: string, a: string) => { try { await api.post(`/marketplace/offers/${id}/${a}/`); orders.reload(); mine.reload(); incoming.reload(); } catch (x) { setErr(errMsg(x)); } };
  const waitingOnPayment = (orders.data ?? []).some((o) => o.payment?.status === "PENDING" || (o.status === "AWAITING_PAYMENT" && o.payment_mode === "PLATFORM"));
  useInterval(orders.reload, waitingOnPayment ? 4000 : null);
  const pendingIn = (incoming.data ?? []).filter((o) => o.status === "PENDING");
  const pendingOut = (mine.data ?? []).filter((o) => o.status === "PENDING");
  return (
    <>
      <PageHeader title={t("Orders and offers")}>{t("Pay on delivery or pay now with M-Pesa. HAKIO tracks the handover and moves ownership only when both sides have confirmed.")}</PageHeader>
      <div className="space-y-4">
        {err && <Alert kind="error">{err}</Alert>}
        {pendingIn.length > 0 && <Card title={t("Offers on your listings")}><ul className="divide-y divide-line">{pendingIn.map((o) => <li key={o.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"><span><b>{o.title}</b>: {money(o.amount, o.currency)} {t("from @")}{o.buyer}{o.message && <span className="block text-xs text-muted">"{o.message}"</span>}</span><span className="flex gap-2"><Button onClick={() => respond(o.id, "accept")}>{t("Accept")}</Button><Button variant="secondary" onClick={() => respond(o.id, "decline")}>{t("Decline")}</Button></span></li>)}</ul></Card>}
        {pendingOut.length > 0 && <Card title={t("Your pending offers")}><ul className="divide-y divide-line">{pendingOut.map((o) => <li key={o.id} className="flex items-center justify-between py-3 text-sm"><span>{o.title}: {money(o.amount, o.currency)}</span><Button variant="ghost" onClick={() => respond(o.id, "withdraw")}>{t("Withdraw")}</Button></li>)}</ul></Card>}
        {orders.loading && !orders.data ? <Spinner /> : !orders.data?.length ? <EmptyState title={t("No orders yet")} action={<Link to="/marketplace" className="font-semibold text-hakio-blue-dark underline">{t("Browse the marketplace")}</Link>}>{t("Orders appear here when you buy or sell.")}</EmptyState> : <ul className="space-y-3">{orders.data.map((o) => <OrderCard key={o.id} o={o} reload={orders.reload} />)}</ul>}
      </div>
    </>
  );
}
