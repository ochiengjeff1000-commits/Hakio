import { useEffect, useRef, useState } from "react";
import type { FormEvent, PointerEvent } from "react";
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

/** Branded, draggable HAKIO AI assistant. The launcher position is remembered on this device. */
type AssistantPosition = { x: number; y: number };
const ASSISTANT_POSITION_KEY = "hakio-ai-launcher-position";
const LAUNCHER_SIZE = 76;

function readAssistantPosition(): AssistantPosition | null {
  try {
    const raw = window.localStorage.getItem(ASSISTANT_POSITION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AssistantPosition;
    if (Number.isFinite(parsed.x) && Number.isFinite(parsed.y)) return parsed;
  } catch { /* Ignore unavailable storage or malformed saved positions. */ }
  return null;
}

function clampAssistantPosition(x: number, y: number): AssistantPosition {
  return {
    x: Math.max(8, Math.min(x, window.innerWidth - LAUNCHER_SIZE - 8)),
    y: Math.max(8, Math.min(y, window.innerHeight - LAUNCHER_SIZE - 8)),
  };
}

export function SupportChat({ lang }: { lang: string }) {
  const t = useT();
  const st = useAIStatus();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [log, setLog] = useState<{ q: string; a: string | null; note?: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [position, setPosition] = useState<AssistantPosition | null>(() => typeof window === "undefined" ? null : readAssistantPosition());
  const dragRef = useRef<{ pointerId: number; dx: number; dy: number; moved: boolean } | null>(null);
  const suppressClick = useRef(false);

  useEffect(() => {
    if (!position) return;
    try { window.localStorage.setItem(ASSISTANT_POSITION_KEY, JSON.stringify(position)); } catch { /* Position remains usable for this session. */ }
  }, [position]);

  useEffect(() => {
    const onResize = () => setPosition((p) => p ? clampAssistantPosition(p.x, p.y) : p);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  if (!st?.features?.support) return null;

  const ask = async (question = q) => {
    if (question.trim().length < 5 || busy) return;
    setBusy(true);
    try {
      const r = await api.post<{ answer: string | null; note: string }>("/ai/support/", { question: question.trim(), language: lang }, false);
      setLog((l) => [...l, { q: question.trim(), a: r.answer, note: r.note }]);
      setQ("");
    } catch (x) {
      setLog((l) => [...l, { q: question.trim(), a: null, note: errMsg(x) }]);
    } finally { setBusy(false); }
  };

  const onPointerDown = (e: PointerEvent<HTMLButtonElement>) => {
    if (e.button !== 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    dragRef.current = { pointerId: e.pointerId, dx: e.clientX - rect.left, dy: e.clientY - rect.top, moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: PointerEvent<HTMLButtonElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== e.pointerId) return;
    if (Math.abs(e.movementX) + Math.abs(e.movementY) > 1) drag.moved = true;
    if (drag.moved) setPosition(clampAssistantPosition(e.clientX - drag.dx, e.clientY - drag.dy));
  };
  const onPointerUp = (e: PointerEvent<HTMLButtonElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== e.pointerId) return;
    suppressClick.current = drag.moved;
    dragRef.current = null;
  };
  const toggleOpen = () => {
    if (suppressClick.current) { suppressClick.current = false; return; }
    setOpen((v) => !v);
  };

  return (
    <div className="pointer-events-none fixed inset-0 z-[60]">
      {open && (
        <section role="dialog" aria-label={t("HAKIO AI assistant")} aria-modal="false"
          className="pointer-events-auto fixed bottom-24 right-4 flex max-h-[min(650px,calc(100dvh-7rem))] w-[min(390px,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-blue-200/70 bg-white shadow-[0_24px_80px_rgba(7,25,58,.28)] sm:bottom-28 sm:right-6">
          <header className="relative flex items-center gap-3 bg-gradient-to-r from-[#071a3d] via-[#0b3470] to-[#0754a5] px-4 py-3.5 text-white">
            <span className="absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-cyan-300 via-white/40 to-orange-400" />
            <span className="grid h-12 w-12 shrink-0 place-items-center overflow-hidden rounded-full border border-cyan-200/70 bg-white/10 shadow-[0_0_22px_rgba(34,211,238,.3)]">
              <img src="/hakio-ai-mascot.webp" alt="" className="h-12 w-12 object-contain" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="font-extrabold tracking-wide">{t("HAKIO")} <span className="text-orange-300">{t("AI")}</span></p>
              <p className="mt-0.5 flex items-center gap-1.5 text-xs text-blue-100"><span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,.8)]" />{t("Your intelligent assistant")}</p>
            </div>
            <button type="button" onClick={() => setOpen(false)} aria-label={t("Close assistant")} className="rounded-lg p-2 text-white/80 transition hover:bg-white/10 hover:text-white">{t("×")}</button>
          </header>
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-gradient-to-b from-slate-50 to-white p-4 text-sm" aria-live="polite">
            {log.length === 0 && (
              <div className="flex gap-2.5">
                <img src="/hakio-ai-mascot.webp" alt={t("HAKIO AI")} className="h-9 w-9 shrink-0 rounded-xl bg-blue-50 object-contain p-0.5" />
                <div className="rounded-2xl rounded-tl-sm border border-blue-100 bg-white p-3 shadow-sm">
                  <p className="font-bold text-navy-900">{t("Hello! I'm HAKIO AI.")}</p>
                  <p className="mt-1 leading-relaxed text-slate-600">{t("Ask me about products, verification, ownership, reports, the marketplace, or how to use HAKIO. I will guide you to the right place.")}</p>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {[t("How do I verify a product?"), t("How does ownership transfer work?")].map((suggestion) => (
                      <button key={suggestion} type="button" onClick={() => { setQ(suggestion); void ask(suggestion); }} className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1.5 text-left text-xs font-semibold text-blue-900 transition hover:border-blue-400 hover:bg-blue-100">{suggestion}</button>
                    ))}
                  </div>
                </div>
              </div>
            )}
            {log.map((m, i) => (
              <div key={i} className="space-y-1.5">
                <p className="ml-8 rounded-2xl rounded-tr-sm bg-[#0b3470] px-3 py-2.5 text-white shadow-sm">{m.q}</p>
                <div className="flex items-start gap-2">
                  <img src="/hakio-ai-mascot.webp" alt="" className="h-7 w-7 shrink-0 rounded-lg bg-blue-50 object-contain" />
                  <p className="min-w-0 rounded-2xl rounded-tl-sm border border-slate-100 bg-white px-3 py-2.5 leading-relaxed text-slate-700 shadow-sm">{m.a ?? m.note}</p>
                </div>
              </div>
            ))}
            {busy && <div className="flex items-center gap-2 pl-1 text-xs text-slate-500"><Spinner small />{t("HAKIO AI is thinking...")}</div>}
          </div>
          <form className="border-t border-slate-100 bg-white p-3" onSubmit={(e) => { e.preventDefault(); void ask(); }}>
            <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-1.5 focus-within:border-blue-400 focus-within:ring-2 focus-within:ring-blue-100">
              <input value={q} onChange={(e) => setQ(e.target.value)} aria-label={t("Ask HAKIO AI a question")} placeholder={t("Ask me anything about HAKIO...")} className="min-w-0 flex-1 bg-transparent px-2 py-2 text-sm text-slate-800 outline-none placeholder:text-slate-400" maxLength={500} />
              <button type="submit" disabled={busy || q.trim().length < 5} aria-label={t("Send question")} className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-gradient-to-br from-blue-600 to-blue-800 text-white shadow-sm transition hover:from-blue-700 hover:to-blue-900 disabled:cursor-not-allowed disabled:opacity-40">➤</button>
            </div>
            <p className="mt-2 text-center text-[10px] text-slate-400">{t("Never share your password or verification codes.")}</p>
          </form>
        </section>
      )}
      <div className="pointer-events-auto fixed group" style={position ? { left: position.x, top: position.y } : { right: 22, bottom: 22 }}>
        <button type="button" onClick={toggleOpen} onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={onPointerUp}
          aria-label={open ? t("Close HAKIO AI") : t("Open HAKIO AI")} aria-expanded={open} title={t("Drag to move HAKIO AI · Click to chat")}
          className="relative grid h-[76px] w-[76px] touch-none select-none place-items-center rounded-full border-2 border-white/90 bg-gradient-to-br from-[#071a3d] via-[#0754a5] to-[#0b3470] shadow-[0_8px_28px_rgba(0,73,160,.42)] transition-transform duration-200 hover:scale-105 active:scale-95">
          <span className="absolute -inset-1 rounded-full border border-cyan-300/70 opacity-70 transition group-hover:scale-110 group-hover:opacity-100" />
          <img src="/hakio-ai-mascot.webp" alt="" draggable={false} className="relative h-[68px] w-[68px] object-contain drop-shadow-[0_2px_8px_rgba(34,211,238,.35)]" />
          <span className="absolute -right-1 -top-1 rounded-full border-2 border-white bg-orange-400 px-1.5 py-0.5 text-[9px] font-black tracking-wide text-[#071a3d] shadow">{t("AI")}</span>
        </button>
        <span className="pointer-events-none absolute -bottom-7 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full border border-blue-100 bg-white/95 px-2.5 py-1 text-[10px] font-bold text-[#0b3470] opacity-0 shadow transition group-hover:opacity-100">{t("HAKIO AI ·")} {t("Drag to move")}</span>
      </div>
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
