import { tr } from "../i18n";
import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "../services/api";

/** Loads `path` (or does nothing when null) and exposes loading/error/reload. */
export function useFetch<T>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(!!path);
  const load = useCallback(async () => {
    if (!path) return;
    setLoading(true);
    try { setData(await api.get<T>(path)); setError(null); }
    catch (e) { setError(e instanceof ApiError ? e : new ApiError(0, "network", tr("We couldn't reach HAKIO. Check your connection."))); }
    finally { setLoading(false); }
  }, [path]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [load, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error, loading, reload: load, setData };
}

export const errMsg = (e: unknown) => (e instanceof ApiError ? e.message : tr("We couldn't reach HAKIO. Try again."));
