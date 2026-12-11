import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Logo, cx } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { ThemeToggle } from "../context/ThemeContext";
import { LanguageSwitcher } from "../components/LanguageSwitcher";
import { useUnreadMessages } from "../hooks/useUnreadMessages";
import { tt, useT } from "../i18n";

const NAV = [
  { to: "/app", label: tt("Dashboard"), end: true },
  { to: "/app/products", label: tt("My products") },
  { to: "/app/sell", label: tt("Sell") },
  { to: "/app/orders", label: tt("Orders") },
  { to: "/app/messages", label: tt("Messages") },
  { to: "/app/verification", label: tt("Verification") },
  { to: "/app/organization", label: tt("Organization") },
  { to: "/app/billing", label: tt("Billing") },
  { to: "/app/notifications", label: tt("Notifications") },
  { to: "/app/profile", label: tt("Profile") },
  { to: "/app/security", label: tt("Security") },
  { to: "/app/settings", label: tt("Settings") },
];

const linkCls = ({ isActive }: { isActive: boolean }) =>
  cx("flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold transition-colors", isActive ? "bg-navy-900 text-white" : "text-navy-900 hover:bg-navy-50");

export function AppLayout() {
  const { user, signOut } = useAuth();
  const t = useT();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const unreadMessages = useUnreadMessages(!!user);
  const isStaff = !!user?.permissions.length;
  const out = async () => { await signOut(); nav("/login", { replace: true }); };
  const badge = (n: number, label: string) => <span className="rounded-full bg-hakio-orange px-2 py-0.5 text-xs font-bold text-navy-950" aria-label={label}>{n}</span>;

  const links = (
    <nav aria-label={t("Main")} className="flex flex-col gap-1">
      <Link to="/" onClick={() => setOpen(false)} className="mb-2 flex items-center gap-3 rounded-lg border border-line px-3 py-2.5 text-sm font-semibold text-navy-900 hover:bg-navy-50">
        <span className="flex-1">{t("Back to home page")}</span>
      </Link>
      {isStaff && (
        <NavLink to="/app/staff" onClick={() => setOpen(false)} className={linkCls}>
          <span className="flex-1">{t("Admin console")}</span>
        </NavLink>
      )}
      {NAV.map((n) => (
        <NavLink key={n.to} to={n.to} end={!!n.end} onClick={() => setOpen(false)} className={linkCls}>
          <span className="flex-1">{t(n.label)}</span>
          {n.to.endsWith("notifications") && !!user?.unread_notifications && badge(user.unread_notifications, t("{n} unread", { n: user.unread_notifications }))}
          {n.to.endsWith("messages") && unreadMessages > 0 && badge(unreadMessages, t("{n} unread", { n: unreadMessages }))}
        </NavLink>
      ))}
    </nav>
  );
  const prefs = (
    <div className="mt-3 flex flex-wrap items-center gap-3">
      <ThemeToggle />
      <LanguageSwitcher />
    </div>
  );
  return (
    <div className="min-h-screen bg-surface lg:flex">
      <a href="#main" className="skip-link">{t("Skip to content")}</a>
      <aside className="app-sidebar sticky top-0 hidden h-screen w-[278px] shrink-0 flex-col overflow-y-auto p-5 lg:flex">
        <div className="mb-6 border-b border-line pb-5"><Logo className="h-12" to="/app" /><p className="mt-2 pl-1 text-[10px] font-extrabold uppercase tracking-[.18em] text-muted">{t("Your HAKIO workspace")}</p></div>
        {links}
        <div className="mt-auto border-t border-line pt-4 text-sm">
          <p className="truncate font-semibold text-navy-900">{user?.first_name} {user?.last_name}</p>
          <p className="truncate text-xs text-muted">@{user?.username}</p>
          <button onClick={out} className="mt-3 text-sm font-semibold text-muted hover:text-navy-900">{t("Sign out")}</button>
          {prefs}
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="app-topbar sticky top-0 z-30 flex items-center justify-between border-b border-line px-4 py-2 lg:hidden">
          <Logo className="h-10" to="/app" />
          <div className="flex items-center gap-2">
            <Link to="/" className="rounded-lg px-3 py-2 text-sm font-semibold text-navy-900 hover:bg-navy-50">{t("Home")}</Link>
            <button onClick={() => setOpen(!open)} aria-expanded={open} aria-controls="mobile-nav" aria-label={open ? t("Close menu") : t("Open menu")} className="rounded-lg border border-line px-3 py-2 text-sm font-semibold text-navy-900 hover:bg-navy-50">
              {open ? t("Close") : t("Menu")}
            </button>
          </div>
        </header>
        {open && (
          <div id="mobile-nav" className="border-b border-line bg-white p-3 lg:hidden">
            {links}
            <button onClick={out} className="mt-2 flex w-full rounded-lg px-3 py-2.5 text-sm font-semibold text-muted hover:bg-navy-50">{t("Sign out")}</button>
            <div className="px-3 pb-2">{prefs}</div>
          </div>
        )}
        <main id="main" className="app-content mx-auto w-full px-4 py-6 sm:px-6 sm:py-8 lg:px-10"><Outlet /></main>
      </div>
    </div>
  );
}
