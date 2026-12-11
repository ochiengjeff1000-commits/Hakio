import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Alert, Button, EmptyState, PageHeader, Spinner, cx } from "../components/ui";
import { errMsg } from "../hooks/useFetch";
import { useInterval } from "../hooks/useInterval";
import { useI18n, tr } from "../i18n";
import { api } from "../services/api";

interface Conv { id: string; title: string; with: string; last_message: string; last_message_at?: string; unread: number }
interface Msg { id: string; mine: boolean; body: string; at: string; pending?: boolean; failed?: string }
interface ThreadResponse { title: string; with: string; seen_until: string | null; incremental: boolean; messages: Msg[] }

const THREAD_POLL_MS = 3000;
const LIST_POLL_MS = 8000;

export default function Messages() {
  const { t, lang } = useI18n();
  const [params, setParams] = useSearchParams();
  const active = params.get("c");

  // ---- conversation list (refreshed quietly in the background, no spinner flicker)
  const [convs, setConvs] = useState<Conv[] | null>(null);
  const [listErr, setListErr] = useState("");
  const loadConvs = useCallback(async () => {
    try { setConvs(await api.get<Conv[]>("/marketplace/conversations/")); setListErr(""); } catch (x) { setListErr(errMsg(x)); }
  }, []);
  useEffect(() => { loadConvs(); }, [loadConvs]);
  useInterval(loadConvs, LIST_POLL_MS);

  // ---- open thread
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [pending, setPending] = useState<Msg[]>([]);
  const [meta, setMeta] = useState<{ title: string; with: string; seenUntil: string | null } | null>(null);
  const [loading, setLoading] = useState(false);
  const [threadErr, setThreadErr] = useState("");
  const [body, setBody] = useState("");
  const activeRef = useRef<string | null>(null);
  const lastAt = useRef<string | null>(null);
  const busy = useRef(false);

  const pull = useCallback(async (full: boolean) => {
    const id = activeRef.current;
    if (!id || busy.current) return;
    busy.current = true;
    try {
      const q = !full && lastAt.current ? `?after=${encodeURIComponent(lastAt.current)}` : "";
      const d = await api.get<ThreadResponse>(`/marketplace/conversations/${id}/${q}`);
      if (activeRef.current !== id) return;           // user switched conversation while this was in flight
      setMeta({ title: d.title, with: d.with, seenUntil: d.seen_until });
      setMsgs((prev) => {
        const base = full ? [] : prev;
        const known = new Set(base.map((m) => m.id));
        const add = d.messages.filter((m) => !known.has(m.id));
        const next = add.length ? [...base, ...add] : base;
        if (next.length) lastAt.current = next[next.length - 1].at;
        return next;
      });
      if (d.messages.length && !d.messages.every((m) => m.mine)) loadConvs();   // clears the unread badge in the list
      setThreadErr("");
    } catch (x) { setThreadErr(errMsg(x)); }
    finally { if (activeRef.current === id) { busy.current = false; setLoading(false); } }
  }, [loadConvs]);

  useEffect(() => {
    activeRef.current = active; lastAt.current = null; busy.current = false;
    setMsgs([]); setPending([]); setMeta(null); setThreadErr(""); setBody("");
    if (active) { setLoading(true); pull(true); } else setLoading(false);
  }, [active, pull]);
  useInterval(() => { if (activeRef.current) pull(false); }, active ? THREAD_POLL_MS : null);

  // ---- scrolling: follow new messages only if the reader is already at the bottom (or just sent one)
  const box = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const onScroll = () => { const el = box.current; if (el) stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80; };
  useLayoutEffect(() => { const el = box.current; if (el && stick.current) el.scrollTop = el.scrollHeight; }, [msgs, pending]);

  const send = async (text = body) => {
    const clean = text.trim();
    if (!clean || !active) return;
    const tempId = `pending-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    stick.current = true;
    setPending((p) => [...p, { id: tempId, mine: true, body: clean, at: new Date().toISOString(), pending: true }]);
    setBody("");
    try {
      await api.post(`/marketplace/conversations/${active}/`, { body: clean });
      await pull(false);
      setPending((p) => p.filter((m) => m.id !== tempId));
      loadConvs();
    } catch (x) {
      setPending((p) => p.map((m) => (m.id === tempId ? { ...m, pending: false, failed: errMsg(x) } : m)));
    }
  };
  const retry = (m: Msg) => { setPending((p) => p.filter((x) => x.id !== m.id)); send(m.body); };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => { if (e.key === tr("Enter") && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } };

  const time = (iso: string) => new Intl.DateTimeFormat(lang, { hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
  const day = (iso: string) => new Intl.DateTimeFormat(lang, { weekday: "short", day: "numeric", month: "short" }).format(new Date(iso));
  const all = [...msgs, ...pending];
  const lastMineReal = [...msgs].reverse().find((m) => m.mine);
  const seen = !!(lastMineReal && meta?.seenUntil && new Date(meta.seenUntil) >= new Date(lastMineReal.at));

  return (
    <>
      <PageHeader title={t("Messages")}>{t("Chat with buyers and sellers about a listing. Keep payments and handover inside HAKIO's order flow.")}</PageHeader>
      {listErr && !convs && <Alert kind="error">{listErr}</Alert>}
      {!convs && !listErr ? <Spinner /> : convs && !convs.length ? <EmptyState title={t("No conversations yet")}>{t("Open a listing and choose \"Message the seller\".")}</EmptyState> : convs && (
        <div className="grid gap-4 md:grid-cols-[280px_1fr]">
          <ul className={cx("space-y-2", active && "hidden md:block")} aria-label={t("Conversations")}>
            {convs.map((c) => (
              <li key={c.id}>
                <button onClick={() => setParams({ c: c.id })} aria-current={active === c.id ? "true" : undefined}
                  className={cx("w-full rounded-xl border p-3 text-left text-sm", active === c.id ? "border-navy-900 bg-navy-50" : "border-line bg-white hover:bg-navy-50")}>
                  <span className="flex items-start justify-between gap-2">
                    <span className="font-semibold text-navy-900">{c.title}</span>
                    {c.unread > 0 && <span className="shrink-0 rounded-full bg-hakio-orange px-2 py-0.5 text-xs font-bold text-navy-950">{t("{n} new", { n: c.unread })}</span>}
                  </span>
                  <span className="mt-0.5 block text-xs text-muted">{t("with @{name}", { name: c.with })}</span>
                  <span className="mt-0.5 block truncate text-xs text-muted">{c.last_message}</span>
                </button>
              </li>
            ))}
          </ul>
          <div className={cx("flex min-h-[420px] flex-col rounded-xl border border-line bg-white", !active && "hidden md:flex")}>
            {!active ? <p className="m-auto p-6 text-sm text-muted">{t("Select a conversation.")}</p> : loading && !meta ? <div className="m-auto p-6"><Spinner /></div> : (
              <>
                <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
                  <div className="min-w-0"><p className="truncate font-bold text-navy-900">{meta?.title}</p>{meta && <p className="text-xs text-muted">{t("with @{name}", { name: meta.with })}</p>}</div>
                  <Button variant="ghost" className="md:hidden" onClick={() => setParams({})}>{t("Back")}</Button>
                </div>
                <div ref={box} onScroll={onScroll} className="flex-1 space-y-2 overflow-y-auto px-4 py-3" style={{ maxHeight: "min(60vh, 520px)" }} role="log" aria-live="polite" aria-label={t("Conversation")}>
                  {threadErr && <Alert kind="error">{threadErr}</Alert>}
                  {!all.length && !threadErr && <p className="py-8 text-center text-sm text-muted">{t("No messages yet. Say hello.")}</p>}
                  {all.map((m, i) => {
                    const newDay = i === 0 || day(all[i - 1].at) !== day(m.at);
                    return (
                      <div key={m.id}>
                        {newDay && <p className="my-2 text-center text-[11px] font-semibold uppercase tracking-wide text-muted">{day(m.at)}</p>}
                        <div className={cx("flex flex-col", m.mine ? "items-end" : "items-start")}>
                          <div className={cx("max-w-[82%] whitespace-pre-wrap break-words rounded-2xl px-3.5 py-2 text-sm", m.mine ? "chat-bubble-mine" : "chat-bubble-theirs", m.pending && "opacity-60")}>{m.body}</div>
                          <p className="mt-0.5 text-[11px] text-muted">
                            {m.pending ? t("Sending…") : m.failed ? <span className="text-danger">{t("Not sent.")} <button type="button" className="font-bold underline" onClick={() => retry(m)}>{t("Retry")}</button></span> : time(m.at)}
                            {m.mine && !m.pending && !m.failed && m.id === lastMineReal?.id && seen ? ` · ${t("Seen")}` : ""}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </div>
                <form onSubmit={(e) => { e.preventDefault(); send(); }} className="flex items-end gap-2 border-t border-line p-3">
                  <textarea value={body} onChange={(e) => setBody(e.target.value)} onKeyDown={onKey} rows={1} maxLength={2000} aria-label={t("Message")} placeholder={t("Write a message")}
                    className="block max-h-32 min-h-[44px] w-full flex-1 resize-none rounded-lg border border-line px-3 py-2.5 text-sm" />
                  <Button type="submit" disabled={!body.trim()}>{t("Send")}</Button>
                </form>
                <p className="px-4 pb-3 text-[11px] text-muted">{t("Press Enter to send, Shift+Enter for a new line.")}</p>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
