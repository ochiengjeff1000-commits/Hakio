import { useCallback, useEffect, useState } from "react";
import { api } from "../services/api";
import { useInterval } from "./useInterval";

/** Total unread chat messages for the signed-in user, refreshed in the background (drives the badge beside "Messages"). */
export function useUnreadMessages(enabled: boolean) {
  const [n, setN] = useState(0);
  const load = useCallback(async () => {
    try { const rows = await api.get<{ unread: number }[]>("/marketplace/conversations/"); setN(rows.reduce((a, c) => a + (c.unread || 0), 0)); } catch { /* badge is best-effort */ }
  }, []);
  useEffect(() => { if (enabled) load(); }, [enabled, load]);
  useInterval(load, enabled ? 20000 : null);
  return n;
}
