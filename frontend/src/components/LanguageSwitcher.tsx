import { useEffect } from "react";
import { useAuth } from "../context/AuthContext";
import { useI18n } from "../i18n";
import { api } from "../services/api";

/** Picks the interface language. Signed-in users also have it saved to their profile so emails follow it. */
export function LanguageSwitcher({ className = "" }: { className?: string }) {
  const { lang, languages, setLang, machine, loading, t } = useI18n();
  const { user } = useAuth();
  const choose = (code: string) => {
    localStorage.setItem("hakio.lang.explicit", "1");
    setLang(code);
    if (user) api.patch("/account/profile/", { preferred_language: code }).catch(() => {});
  };
  return (
    <div className={className}>
      <label className="sr-only" htmlFor="lang">{t("Language")}</label>
      <select id="lang" value={lang} onChange={(e) => choose(e.target.value)} className="max-w-[9rem] rounded-lg border border-line bg-white px-2 py-1.5 text-sm text-navy-900" aria-busy={loading}>
        {(languages.length ? languages : [{ code: "en", name: "English", rtl: false }]).map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
      </select>
      {machine && <p className="mt-1 text-[11px] text-muted">{t("Machine-translated. Some wording may be off.")}</p>}
    </div>
  );
}

/** Applies a signed-in user's saved language once per login. */
export function LanguageSync() {
  const { user } = useAuth();
  const { setLang, lang } = useI18n();
  const pref = user?.profile?.preferred_language;
  useEffect(() => { if (pref && pref !== lang && !localStorage.getItem("hakio.lang.explicit")) setLang(pref); }, [pref]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}
