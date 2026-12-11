import { Link, Outlet } from "react-router-dom";
import { Logo } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { LanguageSwitcher } from "../components/LanguageSwitcher";
import { ThemeToggle } from "../context/ThemeContext";
import { useT } from "../i18n";

export function PublicLayout() {
  const { user } = useAuth();
  const t = useT();
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <header className="sticky top-0 z-40 border-b border-line bg-white/90 backdrop-blur-xl">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-8">
          <Logo className="h-11 sm:h-12" />
          <nav aria-label={t("Main")} className="flex items-center gap-1 text-sm font-semibold sm:gap-2">
            <ThemeToggle className="hidden sm:inline-flex" />
            <LanguageSwitcher className="hidden sm:block" />
            <Link to="/" className="rounded-lg px-3 py-2 text-navy-900 hover:bg-navy-50">{t("Home")}</Link>
            <Link to="/marketplace" className="rounded-lg px-3 py-2 text-navy-900 hover:bg-navy-50">{t("Marketplace")}</Link>
            <Link to="/check" className="hidden rounded-lg px-3 py-2 text-navy-900 hover:bg-navy-50 sm:block">{t("Check a product")}</Link>
            {user && !!user.permissions.length && <Link to="/app/staff" className="hidden rounded-lg px-3 py-2 text-navy-900 hover:bg-navy-50 sm:block">{t("Admin console")}</Link>}
            {user ? <Link to="/app" className="rounded-lg bg-navy-900 px-4 py-2 text-white hover:bg-navy-800">{t("Dashboard")}</Link> : <>
              <Link to="/login" className="rounded-lg px-3 py-2 text-navy-900 hover:bg-navy-50">{t("Sign in")}</Link>
              <Link to="/register" className="hidden rounded-lg bg-navy-900 px-4 py-2 text-white hover:bg-navy-800 sm:block">{t("Create account")}</Link></>}
          </nav>
        </div>
      </header>
      <main id="main" className="flex-1"><Outlet /></main>
      <footer className="border-t border-line bg-white">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-8 text-xs text-muted sm:flex-row sm:items-center sm:justify-between sm:px-8">
          <p>{t("© HAKIO.")} {t("Product Tracking & Anti-Theft Solution")}</p>
          <div className="flex flex-col gap-2 sm:items-end"><div className="flex flex-wrap items-center gap-3 sm:justify-end"><ThemeToggle /></div><p>{t("HAKIO never asks for your password or verification code by email, phone or chat.")}</p><LanguageSwitcher /></div>
        </div>
      </footer>
    </div>
  );
}

export function AuthCard({ title, subtitle, children, wide }: { title: string; subtitle?: string; children: React.ReactNode; wide?: boolean }) { const t = useT();
  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-8 sm:py-12">
      <div className={`mx-auto grid overflow-hidden rounded-3xl border border-line bg-white shadow-sm ${wide ? "max-w-5xl" : "max-w-4xl"} md:grid-cols-[.78fr_1fr]`}>
        <aside className="auth-aside relative hidden min-h-[560px] flex-col justify-between overflow-hidden p-9 md:flex">
          <div className="absolute inset-0 opacity-35" style={{ backgroundImage: "linear-gradient(180deg,rgba(10,27,23,.2),rgba(10,27,23,.92)),url(/images/laptop_showcase.webp)", backgroundSize: "cover", backgroundPosition: "center" }} />
          <div className="relative"><span className="rounded-full border border-white/20 bg-white/10 px-3 py-2 text-[10px] font-extrabold uppercase tracking-[.18em] text-emerald-100">{t("HAKIO · Product trust")}</span><h2 className="mt-8 text-4xl font-extrabold leading-tight tracking-tight">{t("Know the product. Understand its story.")}</h2><p className="mt-4 max-w-xs text-sm leading-7 text-white/70">{t("A lasting digital identity for the devices you own, buy, sell and service.")}</p></div>
          <div className="relative rounded-2xl border border-white/15 bg-white/10 p-4 backdrop-blur-md"><p className="text-sm font-bold">{t("One identity. Every chapter.")}</p><p className="mt-1 text-xs text-white/60">{t("Identity · Trust · Lifecycle")}</p></div>
        </aside>
        <div className="p-6 sm:p-9 md:p-10">
          <h1 className="text-2xl font-extrabold tracking-tight text-navy-900 sm:text-3xl">{title}</h1>
          {subtitle && <p className="mt-2 text-sm leading-6 text-muted">{subtitle}</p>}
          <div className="mt-7">{children}</div>
        </div>
      </div>
    </div>
  );
}
