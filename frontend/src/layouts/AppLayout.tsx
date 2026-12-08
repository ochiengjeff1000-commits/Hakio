import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { Icon } from "../components/Icons";
import { Logo, cx } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { LanguageSwitcher } from "../components/LanguageSwitcher";
import { tt, useT } from "../i18n";

const NAV = [
  { to: "/app", label: tt("Dashboard"), icon: "home", end: true },
  { to: "/app/products", label: tt("My products"), icon: "shield" },
  { to: "/app/sell", label: tt("Sell"), icon: "tag" },
  { to: "/app/orders", label: tt("Orders"), icon: "bag" },
  { to: "/app/messages", label: tt("Messages"), icon: "chat" },
  { to: "/app/verification", label: tt("Verification"), icon: "check" },
  { to: "/app/organization", label: "Organization", icon: "building" },
  { to: "/app/billing", label: tt("Billing"), icon: "card" },
  { to: "/app/notifications", label: tt("Notifications"), icon: "bell" },
  { to: "/app/profile", label: tt("Profile"), icon: "user" },
  { to: "/app/security", label: tt("Security"), icon: "lock" },
  { to: "/app/settings", label: tt("Settings"), icon: "gear" },
];

export function AppLayout() {
  const { user, signOut } = useAuth();
  const t = useT();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const out = async () => { await signOut(); nav("/login", { replace: true }); };
  const links = (
    <nav aria-label="Main" className="flex flex-col gap-1">
      {[...NAV, ...(user?.permissions.length ? [{ to: "/app/staff", label: tt("Staff console"), icon: "gear", end: false }] : [])].map((n) => (
        <NavLink key={n.to} to={n.to} end={"end" in n ? n.end : false} onClick={() => setOpen(false)}
          className={({ isActive }) => cx("flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold transition-colors", isActive ? "bg-navy-900 text-white" : "text-navy-900 hover:bg-navy-50")}>
          <Icon name={n.icon} />
          <span className="flex-1">{t(n.label)}</span>
          {n.to.endsWith("notifications") && !!user?.unread_notifications && (
            <span className="rounded-full bg-hakio-orange px-2 py-0.5 text-xs font-bold text-navy-950" aria-label={t("{n} unread", { n: user.unread_notifications })}>{user.unread_notifications}</span>
          )}
        </NavLink>
      ))}
    </nav>
  );
  return (
    <div className="min-h-screen bg-surface lg:flex">
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <aside className="app-sidebar sticky top-0 hidden h-screen w-[278px] shrink-0 flex-col p-5 lg:flex">
        <div className="mb-7 border-b border-line pb-5"><Logo className="h-12" to="/app" /><p className="mt-2 pl-1 text-[10px] font-extrabold uppercase tracking-[.18em] text-muted">Your HAKIO workspace</p></div>
        {links}
        <div className="mt-auto border-t border-line pt-4 text-sm">
          <p className="truncate font-semibold text-navy-900">{user?.first_name} {user?.last_name}</p>
          <p className="truncate text-xs text-muted">@{user?.username}</p>
          <button onClick={out} className="mt-3 flex items-center gap-2 text-sm font-semibold text-muted hover:text-navy-900"><Icon name="out" className="h-4 w-4" />{t("Sign out")}</button>
          <LanguageSwitcher className="mt-3" />
        </div>
      </aside>
      <div className="flex-1">
        <header className="app-topbar sticky top-0 z-30 flex items-center justify-between border-b border-line px-4 py-2 lg:hidden">
          <Logo className="h-10" to="/app" />
          <button onClick={() => setOpen(!open)} aria-expanded={open} aria-controls="mobile-nav" aria-label={open ? t("Close menu") : t("Open menu")} className="rounded-lg p-2 text-navy-900 hover:bg-navy-50">
            <Icon name={open ? "close" : "menu"} className="h-6 w-6" />
          </button>
        </header>
        {open && (
          <div id="mobile-nav" className="border-b border-line bg-white p-3 lg:hidden">
            {links}
            <button onClick={out} className="mt-2 flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-sm font-semibold text-muted hover:bg-navy-50"><Icon name="out" className="h-4 w-4" />{t("Sign out")}</button>
            <LanguageSwitcher className="px-3 pb-2" />
          </div>
        )}
        <main id="main" className="app-content mx-auto w-full px-4 py-6 sm:px-6 sm:py-8 lg:px-10"><Outlet /></main>
      </div>
    </div>
  );
}
