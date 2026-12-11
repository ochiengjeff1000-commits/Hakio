import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { StatusGrid } from "../components/Statuses";
import { Alert, Button, Card, Spinner, TextField } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { errMsg, useFetch } from "../hooks/useFetch";
import { API_BASE, api } from "../services/api";
import type { Passport } from "../types";
import { formatDate } from "../utils/validation";
import { useI18n, useT } from "../i18n";
import { AIExplain as Explain } from "../components/AIBits";

export function CheckProduct() {
  const t = useT();
  const nav = useNavigate();
  const [code, setCode] = useState("");
  const submit = (e: FormEvent) => { e.preventDefault(); if (code.trim()) nav(`/p/${encodeURIComponent(code.trim().toUpperCase())}`); };
  return (
    <div className="mx-auto grid max-w-5xl gap-6 px-4 py-10 md:grid-cols-[.9fr_1.1fr] md:items-center sm:px-8">
      <div className="overflow-hidden rounded-3xl bg-navy-900"><img src="https://images.unsplash.com/photo-1498049794561-7780e7231661?auto=format&fit=crop&w=1000&q=85" alt={t("Laptop and electronics")} className="h-64 w-full object-cover opacity-80 md:h-[390px]"/><div className="p-6 text-white"><p className="text-[10px] font-extrabold uppercase tracking-[.18em] text-emerald-200">{t("Check before you trust")}</p><h2 className="mt-2 text-2xl font-extrabold">{t("A product identity you can look up.")}</h2><p className="mt-2 text-sm leading-6 text-white/70">{t("Use a HAKIO ID or scan its QR code to view available product information.")}</p></div></div>
      <div className="rounded-3xl border border-line bg-white p-6 shadow-sm sm:p-8">
        <p className="text-[10px] font-extrabold uppercase tracking-[.18em] text-hakio-blue-dark">{t("HAKIO product lookup")}</p><h1 className="mt-3 text-3xl font-extrabold text-navy-900">{t("Check a product")}</h1>
        <p className="mt-3 text-sm leading-7 text-muted">{t("Enter the HAKIO ID printed on the device's passport or scan its QR code. Check before you buy.")}</p>
        <form onSubmit={submit} className="mt-7 space-y-4"><TextField label={t("HAKIO ID")} placeholder={t("HKO-XXXX-XXXX-XXXX")} value={code} onChange={(e) => setCode(e.target.value)} /><Button type="submit" full>{t("Check")}</Button></form>
        <p className="mt-5 text-sm"><Link to="/scan" className="font-semibold text-hakio-blue-dark underline">{t("Scan a QR code")}</Link></p>
      </div>
    </div>
  );
}

export default function PassportPage() {
  const t = useT();
  const { lang } = useI18n();
  const { code = "" } = useParams();
  const { user } = useAuth();
  const { data, error, loading } = useFetch<Passport>(`/passport/${encodeURIComponent(code)}/`);
  const [flagOpen, setFlagOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  if (loading) return <div className="grid place-items-center py-24"><Spinner /></div>;
  if (error || !data) return <div className="mx-auto max-w-xl px-4 py-12"><Alert kind="warning" title={t("No product found")}>{error?.status === 404 ? t("That HAKIO ID doesn't match any registered product. Treat that as a warning sign if someone is selling it to you.") : error?.message}</Alert><Link to="/check" className="mt-4 inline-block font-semibold text-hakio-blue-dark underline">{t("Try another ID")}</Link></div>;
  const flag = async (e: FormEvent) => { e.preventDefault(); try { const r = await api.post(`/passport/${data.hakio_id}/flag/`, { reason }); setMsg({ kind: "success", text: r.detail }); setFlagOpen(false); } catch (x) { setMsg({ kind: "error", text: errMsg(x) }); } };
  return (
    <div className="mx-auto max-w-3xl space-y-4 px-4 py-8">
      <div className="overflow-hidden rounded-3xl border border-line bg-white shadow-sm">
        <div className="grid md:grid-cols-[1fr_auto] md:items-center">
          <div className="relative min-h-[190px] overflow-hidden bg-navy-900 p-6 text-white sm:p-8"><img src={data.category === "SMARTPHONE" ? "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?auto=format&fit=crop&w=1000&q=82" : "https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=1000&q=82"} alt={data.category.toLowerCase()} className="absolute inset-0 h-full w-full object-cover opacity-30"/><div className="relative"><p className="text-xs font-extrabold uppercase tracking-[.18em] text-emerald-200">{t("Digital product passport")}</p><h1 className="mt-3 text-3xl font-extrabold text-white">{data.brand} {data.model}</h1><p className="mt-2 inline-flex rounded-lg bg-white/10 px-3 py-1.5 font-mono text-sm text-white">{data.hakio_id}</p></div></div>
          <div className="flex items-center justify-center gap-4 p-6"><div><p className="text-xs font-bold text-navy-900">{t("Scan passport")}</p><p className="mt-1 max-w-[120px] text-[11px] leading-5 text-muted">{t("Use this QR code to open the product record.")}</p></div><img src={`${API_BASE}/passport/${data.hakio_id}/qr.svg`} alt={t("QR code for {id}", { id: data.hakio_id })} className="h-24 w-24 rounded-lg border border-line bg-white p-1" /></div>
        </div>
      </div>
      {data.statuses.security !== "CLEAR" && data.statuses.security !== "RECOVERED" && <Alert kind={data.statuses.security === "THEFT_CONFIRMED" ? "error" : "warning"} title={t("Security notice")}>{data.statuses.security_message}</Alert>}
      <Explain code={data.hakio_id} lang={lang} />
      <Card title={t("Verification status")} description={t("Four separate checks. One doesn't imply another.")}><StatusGrid s={data.statuses} /></Card>
      <Card title={t("Identifiers")} description={t("Manufacturer identifiers, partly hidden. Compare the last characters with the device itself.")}>
        <ul className="text-sm">{data.identifiers.map((i) => <li key={i.kind} className="flex justify-between border-b border-line py-1.5"><span className="text-muted">{i.kind}</span><span className="font-mono">{i.masked}</span></li>)}</ul>
        <p className="mt-2 text-xs text-muted">{data.category.toLowerCase()} {t("· registered")} {data.registered_on} · {data.ownership_changes} {t("ownership change")}{data.ownership_changes === 1 ? "" : "s"}</p>
      </Card>
      <Card title={t("History")}>
        <ol className="space-y-3">{data.timeline.map((e, i) => (
          <li key={i} className="border-l-2 border-navy-100 pl-4"><p className="text-sm font-semibold text-navy-900">{e.summary}</p><p className="text-xs text-muted">{formatDate(e.occurred_at)} · {e.source}{e.organization ? ` · ${e.organization}` : ""}</p></li>))}</ol>
      </Card>
      <Card title={t("What this passport doesn't tell you")}><ul className="list-disc space-y-1 pl-5 text-sm text-muted">{data.notes.map((n) => <li key={n}>{n}</li>)}</ul></Card>
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {user ? (flagOpen ? (
        <form onSubmit={flag} className="space-y-3 rounded-xl border border-line bg-white p-5"><TextField label={t("What worries you about this product?")} value={reason} onChange={(e) => setReason(e.target.value)} hint={t("At least 20 characters. The owner isn't told who raised it. HAKIO staff review before anything changes.")} /><div className="flex gap-2"><Button type="submit">{t("Send to HAKIO")}</Button><Button type="button" variant="secondary" onClick={() => setFlagOpen(false)}>{t("Cancel")}</Button></div></form>
      ) : <Button variant="secondary" onClick={() => setFlagOpen(true)}>{t("Report a concern about this product")}</Button>) : <p className="text-sm text-muted"><Link className="font-semibold text-hakio-blue-dark underline" to="/login">{t("Sign in")}</Link> {t("to report a concern.")}</p>}
    </div>
  );
}
