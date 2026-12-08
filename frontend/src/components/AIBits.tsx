import { useState } from "react";
import type { FormEvent } from "react";
import { Alert, Button, Card, Spinner } from "./ui";
import { useFetch, errMsg } from "../hooks/useFetch";
import { useT } from "../i18n";
import { api } from "../services/api";

export interface AIStatus { configured: boolean; evidence_processing: boolean; features: Record<string, boolean> }
let cached: Promise<AIStatus> | null = null;
export const loadAIStatus = () => (cached ??= api.get<AIStatus>("/ai/status/").catch(() => ({ configured: false, evidence_processing: false, features: {} })));
export function useAIStatus() { return useFetch<AIStatus>("/ai/status/").data; }

/** Plain-language explanation of a passport's statuses, in the viewer's language. Hidden unless AI is configured. */
export function AIExplain({ code, lang }: { code: string; lang: string }) {
  const t = useT();
  const st = useAIStatus();
  const [out, setOut] = useState<{ headline: string; points: string[]; before_you_buy: string[]; note: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  if (!st?.features?.passport_explain) return null;
  const go = async () => { setBusy(true); setErr(""); try { setOut(await api.post("/ai/passport-explain/", { hakio_id: code, language: lang }, false)); } catch (x) { setErr(errMsg(x)); } finally { setBusy(false); } };
  return (
    <Card title={t("Explain this in simple words")} description={t("An AI-written summary of the statuses below. The statuses themselves are the record.")}>
      {!out && <Button variant="secondary" onClick={go} loading={busy}>{t("Explain")}</Button>}
      {err && <div className="mt-3"><Alert kind="error">{err}</Alert></div>}
      {busy && !out && <Spinner small />}
      {out && <div className="space-y-2 text-sm"><p className="font-bold text-navy-900">{out.headline}</p><ul className="list-disc space-y-1 pl-5">{out.points.map((p) => <li key={p}>{p}</li>)}</ul>
        <p className="font-semibold text-navy-900">{t("Before you buy")}</p><ul className="list-disc space-y-1 pl-5">{out.before_you_buy.map((p) => <li key={p}>{p}</li>)}</ul><p className="text-xs text-muted">{t("AI-generated.")}</p></div>}
    </Card>
  );
}

/** Floating help assistant grounded in HAKIO's help articles. */
export function SupportChat({ lang }: { lang: string }) {
  const t = useT();
  const st = useAIStatus();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [log, setLog] = useState<{ q: string; a: string | null; note?: string }[]>([]);
  const [busy, setBusy] = useState(false);
  if (!st?.features?.support) return null;
  const ask = async () => {
    if (q.trim().length < 5) return;
    setBusy(true);
    try { const r = await api.post<{ answer: string | null; note: string }>("/ai/support/", { question: q, language: lang }, false); setLog((l) => [...l, { q, a: r.answer, note: r.note }]); setQ(""); }
    catch (x) { setLog((l) => [...l, { q, a: null, note: errMsg(x) }]); } finally { setBusy(false); }
  };
  return (
    <div className="fixed bottom-4 end-4 z-40">
      {open && (
        <div role="dialog" aria-label={t("Help assistant")} className="mb-2 w-80 max-w-[90vw] rounded-xl border border-line bg-white p-3 shadow-lg">
          <p className="mb-2 text-sm font-bold text-navy-900">{t("Help assistant")}</p>
          <div className="mb-2 max-h-64 space-y-2 overflow-y-auto text-sm" aria-live="polite">
            {log.length === 0 && <p className="text-muted">{t("Ask how HAKIO works. I answer from HAKIO's help articles. I'll never ask for your password or a code.")}</p>}
            {log.map((m, i) => <div key={i}><p className="rounded bg-navy-50 p-2 text-navy-900">{m.q}</p><p className="mt-1 p-1">{m.a ?? m.note}</p></div>)}
          </div>
          <div className="flex gap-2"><input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && ask()} aria-label={t("Your question")} className="min-w-0 flex-1 rounded-lg border border-line px-2 py-1.5 text-sm" maxLength={500} /><Button onClick={ask} loading={busy}>{t("Ask")}</Button></div>
        </div>)}
      <button onClick={() => setOpen(!open)} aria-expanded={open} className="rounded-full bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white shadow-lg hover:bg-navy-800">{t("Help")}</button>
    </div>
  );
}

/** "Describe what you want" box that turns a sentence into the marketplace's normal filters (validated server-side). */
export function AISearch({ onFilters }: { onFilters: (f: Record<string, string>) => void }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const go = async (e: FormEvent) => {
    e.preventDefault(); if (q.trim().length < 3) return;
    setBusy(true); setMsg("");
    try { const r = await api.post<{ filters: Record<string, string> }>("/ai/search-parse/", { query: q }, false); onFilters(r.filters); setMsg(t("Filters set from your description. Adjust them below.")); }
    catch (x) { setMsg(errMsg(x)); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={go} className="mt-5 flex flex-wrap items-end gap-2 rounded-xl border border-line bg-navy-50 p-3">
      <div className="min-w-[14rem] flex-1"><label className="mb-1 block text-sm font-semibold text-navy-900" htmlFor="aisearch">{t("Describe what you're looking for")}</label>
        <input id="aisearch" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("e.g. Dell laptop under 80,000 shillings in Nairobi")} className="block w-full rounded-lg border border-line bg-white px-3 py-2.5 text-sm" maxLength={300} /></div>
      <Button type="submit" loading={busy}>{t("Find")}</Button>
      {msg && <p className="w-full text-xs text-muted" role="status">{msg}</p>}
    </form>
  );
}
