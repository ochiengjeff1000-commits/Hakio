import { useT } from "../i18n";
import { useEffect, useState } from "react";
import { Alert, Button, EmptyState, PageHeader, Spinner, cx } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";
import type { AppNotification } from "../types";
import { formatDate } from "../utils/validation";

export default function Notifications() { const t = useT();
  const { reload } = useAuth();
  const [items, setItems] = useState<AppNotification[] | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => { api.get<AppNotification[]>("/notifications/").then(setItems).catch(() => setErr(true)); }, []);
  const markAll = async () => { await api.post("/notifications/read-all/"); setItems((l) => l?.map((n) => ({ ...n, read: true })) ?? l); reload(); };
  const markOne = async (n: AppNotification) => { if (n.read) return; await api.post(`/notifications/${n.id}/read/`); setItems((l) => l?.map((x) => (x.id === n.id ? { ...x, read: true } : x)) ?? l); reload(); };
  if (err) return <Alert kind="error">{t("We couldn't load notifications. Refresh to try again.")}</Alert>;
  if (!items) return <Spinner />;
  return (
    <>
      <PageHeader title={t("Notifications")}>{t("Account and security updates.")}</PageHeader>
      {items.length === 0 ? <EmptyState title={t("Nothing here yet")}>{t("Security alerts, invitations and review results will appear here.")}</EmptyState> : (
        <>
          <div className="mb-3 text-right"><Button variant="secondary" onClick={markAll} disabled={items.every((n) => n.read)}>{t("Mark all as read")}</Button></div>
          <ul className="space-y-2">{items.map((n) => (
            <li key={n.id}><button onClick={() => markOne(n)} className={cx("w-full rounded-xl border p-4 text-left", n.read ? "border-line bg-white" : "border-hakio-blue/40 bg-navy-50")}>
              <div className="flex items-start justify-between gap-3"><p className="font-semibold text-navy-900">{n.title}</p>{!n.read && <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-hakio-orange" aria-label={t("Unread")} />}</div>
              {n.body && <p className="mt-0.5 text-sm text-muted">{n.body}</p>}<p className="mt-1 text-xs text-muted">{formatDate(n.created_at)}</p>
            </button></li>))}</ul>
        </>)}
    </>
  );
}
