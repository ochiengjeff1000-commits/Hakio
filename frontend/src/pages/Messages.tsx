import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Alert, Button, EmptyState, PageHeader, Spinner, TextField, cx } from "../components/ui";
import { errMsg, useFetch } from "../hooks/useFetch";
import { api } from "../services/api";

interface Conv { id: string; title: string; with: string; last_message: string; unread: number }
interface Thread { title: string; messages: { id: string; mine: boolean; body: string; at: string }[] }

export default function Messages() {
  const [params, setParams] = useSearchParams();
  const convs = useFetch<Conv[]>("/marketplace/conversations/");
  const active = params.get("c");
  const thread = useFetch<Thread>(active ? `/marketplace/conversations/${active}/` : null, [active]);
  const [body, setBody] = useState("");
  const [err, setErr] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView?.({ block: "end" }); }, [thread.data]);
  const send = async (e: FormEvent) => { e.preventDefault(); setErr(""); if (!body.trim()) return; try { await api.post(`/marketplace/conversations/${active}/`, { body }); setBody(""); thread.reload(); convs.reload(); } catch (x) { setErr(errMsg(x)); } };
  return (
    <>
      <PageHeader title="Messages">Chat with buyers and sellers about a listing. Keep payments and handover inside HAKIO's order flow.</PageHeader>
      {convs.loading ? <Spinner /> : !convs.data?.length ? <EmptyState title="No conversations yet">Open a listing and choose "Message the seller".</EmptyState> : (
        <div className="grid gap-4 md:grid-cols-[260px_1fr]">
          <ul className="space-y-2">{convs.data.map((c) => (
            <li key={c.id}><button onClick={() => setParams({ c: c.id })} className={cx("w-full rounded-xl border p-3 text-left text-sm", active === c.id ? "border-navy-900 bg-navy-50" : "border-line bg-white hover:bg-navy-50")}>
              <p className="font-semibold text-navy-900">{c.title}</p><p className="text-xs text-muted">with @{c.with}</p><p className="truncate text-xs text-muted">{c.last_message}</p>{c.unread > 0 && <span className="mt-1 inline-block rounded-full bg-hakio-orange px-2 py-0.5 text-xs font-bold text-navy-950">{c.unread} new</span>}</button></li>))}</ul>
          <div className="rounded-xl border border-line bg-white p-4">
            {!active ? <p className="text-sm text-muted">Select a conversation.</p> : thread.loading && !thread.data ? <Spinner /> : thread.error ? <Alert kind="error">{thread.error.message}</Alert> : (
              <>
                <p className="mb-3 font-bold text-navy-900">{thread.data?.title}</p>
                <div className="mb-3 max-h-96 space-y-2 overflow-y-auto" aria-live="polite">{thread.data?.messages.map((m) => <div key={m.id} className={cx("max-w-[80%] rounded-lg px-3 py-2 text-sm", m.mine ? "ml-auto bg-navy-900 text-white" : "bg-navy-50 text-navy-900")}>{m.body}</div>)}<div ref={end} /></div>
                {err && <Alert kind="error">{err}</Alert>}
                <form onSubmit={send} className="flex items-end gap-2"><div className="flex-1"><TextField label="Message" value={body} onChange={(e) => setBody(e.target.value)} maxLength={2000} /></div><Button type="submit">Send</Button></form>
              </>)}
          </div>
        </div>)}
    </>
  );
}
