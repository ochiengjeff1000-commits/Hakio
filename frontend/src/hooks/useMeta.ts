import { useEffect, useState } from "react";
import { api } from "../services/api";
import type { MetaOptions } from "../types";

let cache: MetaOptions | null = null;
const FALLBACK: MetaOptions = {
  countries: [{ code: "KE", name: "Kenya" }], languages: [{ code: "en", name: "English" }], organization_types: [],
  legal_versions: {}, otp: { length: 6, ttl_minutes: 10, resend_cooldown_seconds: 60 },
};
export function useMeta() {
  const [meta, setMeta] = useState<MetaOptions | null>(cache);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (cache) return;
    api.get<MetaOptions>("/meta/options/").then((m) => { cache = m; setMeta(m); }).catch(() => setFailed(true));
  }, []);
  return { meta: meta ?? FALLBACK, loaded: !!meta, failed };
}
export const resetMetaCache = () => { cache = null; };
