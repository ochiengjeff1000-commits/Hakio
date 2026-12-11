import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { API_BASE } from "../services/api";

export const RTL = new Set(["ar", "fa", "ur", "he"]);
type Dict = Record<string, string>;
export interface Lang { code: string; name: string; rtl: boolean }

// Hand-written bundles ship with the app (loaded on demand). Every other language comes from the server (AI-translated, cached).
const curated = import.meta.glob("./locales/*.json", { import: "default" }) as Record<string, () => Promise<Dict>>;
export const CURATED = new Set(Object.keys(curated).map((p) => p.match(/locales\/(.+)\.json$/)![1]));

/** Marks a string for extraction without translating it yet (module-level tables). Render with t(). */
export const tt = (s: string) => s;

type TFn = (key: string, params?: Record<string, string | number>) => string;
let currentT: TFn = (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.split(`{${a}}`).join(String(b)), k) : k);
/** Translate outside React components (validation messages, API errors). Always uses the language currently shown. */
export const tr: TFn = (key, params) => currentT(key, params);

interface Ctx {
  lang: string; dir: "ltr" | "rtl"; languages: Lang[]; machine: boolean; loading: boolean;
  setLang: (code: string) => void; t: (key: string, params?: Record<string, string | number>) => string;
}
const I18nContext = createContext<Ctx | null>(null);
const KEY = "hakio.lang";

export function detectLanguage(): string {
  const saved = typeof localStorage !== "undefined" ? localStorage.getItem(KEY) : null;
  if (saved) return saved;
  const nav = typeof navigator !== "undefined" ? navigator.language : "en";
  return nav.startsWith("zh-TW") || nav.startsWith("zh-HK") ? "zh-TW" : nav.split("-")[0] || "en";
}

async function loadBundle(code: string): Promise<{ strings: Dict; machine: boolean } | null> {
  if (code === "en") return { strings: {}, machine: false };
  const loader = curated[`./locales/${code}.json`];
  if (loader) {
    // Hand-written strings win. Anything the app gained since (not yet hand-translated) is filled from the server's cached translation.
    const strings = await loader();
    try {
      const r = await fetch(`${API_BASE}/i18n/${encodeURIComponent(code)}/`);
      if (r.ok) {
        const d = await r.json();
        const extra = (d.strings ?? {}) as Dict;
        const gap = Object.keys(extra).some((k) => !(k in strings));
        return { strings: { ...extra, ...strings }, machine: gap };
      }
    } catch { /* offline or no AI: curated strings only */ }
    return { strings, machine: false };
  }
  try {
    const r = await fetch(`${API_BASE}/i18n/${encodeURIComponent(code)}/`);
    if (!r.ok) return null;
    const d = await r.json();
    return { strings: d.strings ?? {}, machine: !!d.machine_translated };
  } catch { return null; }
}

export function I18nProvider({ children, initial }: { children: ReactNode; initial?: string }) {
  const [lang, setLangState] = useState(initial ?? detectLanguage());
  const [strings, setStrings] = useState<Dict>({});
  const [machine, setMachine] = useState(false);
  const [loading, setLoading] = useState(false);
  // Keep the bundled languages available even when the Django API is offline.
  const bundledLanguages: Lang[] = [
    { code: "en", name: "English", rtl: false },
    { code: "sw", name: "Kiswahili", rtl: false },
    { code: "fr", name: "Français", rtl: false },
    { code: "es", name: "Español", rtl: false },
    { code: "pt", name: "Português", rtl: false },
    { code: "ar", name: "العربية", rtl: true },
    { code: "hi", name: "हिन्दी", rtl: false },
  ];
  const [languages, setLanguages] = useState<Lang[]>(bundledLanguages);

  useEffect(() => {
    let alive = true;
    fetch(`${API_BASE}/i18n/languages/`)
      .then((r) => (r.ok ? r.json() : null))
      .then((serverLanguages: Lang[] | null) => {
        if (!alive || !Array.isArray(serverLanguages)) return;
        // Merge server-provided languages with local bundles; the backend must
        // not remove languages that are usable without it.
        const merged = new Map(bundledLanguages.map((language) => [language.code, language]));
        for (const language of serverLanguages) {
          if (language?.code) merged.set(language.code, language);
        }
        setLanguages(Array.from(merged.values()));
      })
      .catch(() => {
        // The local catalogue remains usable when running frontend-only.
      });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    loadBundle(lang).then((b) => {
      if (!alive) return;
      if (b) { setStrings(b.strings); setMachine(b.machine); }
      else { setStrings({}); setMachine(false); }   // unavailable language: show English rather than a broken page
      setLoading(false);
    });
    return () => { alive = false; };
  }, [lang]);

  const dir: "ltr" | "rtl" = RTL.has(lang.split("-")[0]) ? "rtl" : "ltr";
  useEffect(() => { document.documentElement.lang = lang; document.documentElement.dir = dir; }, [lang, dir]);

  const setLang = useCallback((code: string) => { localStorage.setItem(KEY, code); setLangState(code); }, []);
  const t = useCallback((key: string, params?: Record<string, string | number>) => {
    let s = strings[key] ?? key;
    if (params) for (const [k, v] of Object.entries(params)) s = s.split(`{${k}}`).join(String(v));
    return s;
  }, [strings]);

  currentT = t;
  const value = useMemo(() => ({ lang, dir, languages, machine, loading, setLang, t }), [lang, dir, languages, machine, loading, setLang, t]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

const FALLBACK: Ctx = { lang: "en", dir: "ltr", languages: [], machine: false, loading: false, setLang: () => {}, t: (k, p) => (p ? Object.entries(p).reduce((s, [a, b]) => s.split(`{${a}}`).join(String(b)), k) : k) };
export function useI18n() { return useContext(I18nContext) ?? FALLBACK; }
export function useT() { return useI18n().t; }
