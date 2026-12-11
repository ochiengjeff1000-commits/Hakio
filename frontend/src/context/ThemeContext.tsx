import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { useT } from "../i18n";

export type Theme = "light" | "dark";
const KEY = "hakio.theme";

function initial(): Theme {
  if (typeof document !== "undefined") {
    const set = document.documentElement.getAttribute("data-theme");
    if (set === "dark" || set === "light") return set;
  }
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "dark" || saved === "light") return saved;
    if (typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: dark)").matches) return "dark";
  } catch { /* storage unavailable: default to light */ }
  return "light";
}

const Ctx = createContext<{ theme: Theme; setTheme: (t: Theme) => void } | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(initial);
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    const meta = document.querySelector('meta[name="theme-color"]');
    meta?.setAttribute("content", theme === "dark" ? "#0a0a0b" : "#0e2a24");
  }, [theme]);
  const setTheme = useCallback((t: Theme) => { try { localStorage.setItem(KEY, t); } catch { /* ignore */ } setThemeState(t); }, []);
  const value = useMemo(() => ({ theme, setTheme }), [theme, setTheme]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useTheme() { return useContext(Ctx) ?? { theme: "light" as Theme, setTheme: () => {} }; }

/** Two-option switch: Light / Dark. Text only, remembered on this device. */
export function ThemeToggle({ className = "" }: { className?: string }) {
  const { theme, setTheme } = useTheme();
  const t = useT();
  return (
    <div className={`theme-switch ${className}`} role="group" aria-label={t("Colour theme")}>
      <button type="button" aria-pressed={theme === "light"} onClick={() => setTheme("light")}>{t("Light")}</button>
      <button type="button" aria-pressed={theme === "dark"} onClick={() => setTheme("dark")}>{t("Dark")}</button>
    </div>
  );
}
