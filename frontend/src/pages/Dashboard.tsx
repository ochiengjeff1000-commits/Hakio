import { Link } from "react-router-dom";
import { Alert, Card, PageHeader, Spinner, StatusBadge } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useT } from "../i18n";
import { useFetch } from "../hooks/useFetch";

type SummaryAction = { kind: string; count: number };
type AccountSummary = { summary: string; ai_generated: boolean; actions: SummaryAction[]; waiting_for_other_people: number };

const ACTION_LABELS: Record<string, string> = {
  buyer_payment: "Orders waiting for your payment",
  buyer_collection: "Paid orders to arrange collection for",
  buyer_receipt: "Handed-over devices to check and confirm",
  seller_payment: "Delivery orders where you need to confirm payment received",
  seller_handover: "Paid orders to hand over",
  incoming_offers: "Offers waiting for your response",
  disputes: "Disputed orders to review",
};

export default function Dashboard() {
  const { user } = useAuth();
  const t = useT();
  const assistantSummary = useFetch<AccountSummary>("/ai/account-summary/");
  if (!user) return null;
  const orgNeedsVerification = user.organizations.filter((o) => o.verification_status === "NOT_STARTED" || o.verification_status === "REJECTED");
  return (
    <div className="space-y-6">
      <section className="app-welcome">
        <div className="relative z-10 flex flex-wrap items-end justify-between gap-5">
          <div><p className="text-[10px] font-extrabold uppercase tracking-[.18em] text-emerald-200">{t("HAKIO workspace")}</p><h1 className="mt-3 text-3xl font-extrabold tracking-tight">{t("Welcome, {name}", { name: user.first_name })}</h1><p className="mt-2 max-w-xl text-sm">{t("Your account at a glance. Each check below is tracked separately.")}</p></div>
          <Link to="/app/products/new" className="rounded-xl bg-[#2ed3a0] px-5 py-3 text-sm font-extrabold text-[#0a1b17] shadow-lg">{t("Register a product")}</Link>
        </div>
      </section>
      <PageHeader title={t("Your account overview")}>{t("Manage your devices, identity and activity from one place.")}</PageHeader>
      {user.status === "UNDER_REVIEW" && <div className="mb-4"><Alert kind="warning" title={t("Your account is under review")}>{t("You can view your details, but changes to organizations and roles are paused until the review ends.")}</Alert></div>}
      <Card title={t("Your assistant summary")} description={t("A private summary of orders and offers that may need your attention.")}>
        {assistantSummary.loading && !assistantSummary.data ? <Spinner small label={t("Loading your summary")} /> : assistantSummary.data ? <>
          <p className="text-sm leading-6 text-navy-900">{assistantSummary.data.summary}</p>
          {assistantSummary.data.actions.length > 0 && <ul className="mt-4 space-y-2">
            {assistantSummary.data.actions.map((action) => <li key={action.kind} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-navy-50 px-3 py-2 text-sm">
              <span>{t(ACTION_LABELS[action.kind] ?? "Marketplace items to check", { count: action.count })}</span>
              <Link to="/app/orders" className="font-semibold text-hakio-blue-dark underline">{t("Open orders")}</Link>
            </li>)}
          </ul>}
          {assistantSummary.data.waiting_for_other_people > 0 && <p className="mt-3 text-xs text-muted">{t("You are waiting for a response on {count} offer(s).", { count: assistantSummary.data.waiting_for_other_people })}</p>}
        </> : <p className="text-sm text-muted">{t("Your order summary is temporarily unavailable.")} <Link to="/app/orders" className="font-semibold text-hakio-blue-dark underline">{t("Open orders")}</Link></p>}
      </Card>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <Card title={t("Account")}><dl className="space-y-3 text-sm">
          <div className="flex justify-between gap-3"><dt className="text-muted">{t("Status")}</dt><dd><StatusBadge status={user.status} /></dd></div>
          <div className="flex justify-between gap-3"><dt className="text-muted">{t("Email")}</dt><dd><StatusBadge status={user.email_verified ? "VERIFIED" : "NOT_VERIFIED"} /></dd></div>
          <div className="flex justify-between gap-3"><dt className="text-muted">{t("Identity")}</dt><dd><StatusBadge status={user.identity_verification} /></dd></div>
          <div className="flex justify-between gap-3"><dt className="text-muted">{t("Type")}</dt><dd className="font-semibold text-navy-900">{user.account_type === "BUSINESS" ? t("Business") : t("Individual")}</dd></div>
        </dl><Link to="/app/verification" className="mt-5 inline-flex text-sm font-bold text-hakio-blue-dark">{t("See what each status means")}</Link></Card>
        <Card title={t("Your roles")}><ul className="flex flex-wrap gap-2">
          {user.roles.length ? user.roles.map((r) => <li key={r} className="rounded-full bg-navy-50 px-3 py-1.5 text-xs font-bold text-navy-900">{r.replace(/_/g, " ")}</li>) : <li className="text-sm text-muted">{t("No platform roles yet.")}</li>}
        </ul><Link to="/app/settings" className="mt-5 inline-flex text-sm font-bold text-hakio-blue-dark">{t("Request another role")}</Link></Card>
        <div className="relative min-h-[220px] overflow-hidden rounded-2xl bg-navy-50 p-5"><img src="/images/laptop.webp" alt={t("Laptop computer")} className="absolute inset-0 h-full w-full object-cover opacity-25"/><div className="relative flex h-full flex-col justify-between"><div><span className="text-[10px] font-extrabold uppercase tracking-[.17em] text-hakio-blue-dark">{t("Your product journey")}</span><h3 className="mt-3 max-w-[220px] text-2xl font-extrabold leading-tight text-navy-900">{t("Every device has a story worth keeping.")}</h3></div><Link to="/app/products/new" className="mt-6 inline-flex w-fit rounded-xl bg-navy-900 px-4 py-2.5 text-xs font-extrabold text-white">{t("Register your first device")}</Link></div></div>
        <Card title={t("Organizations")} className="sm:col-span-2 xl:col-span-2">
          {user.organizations.length === 0 ? <p className="text-sm text-muted">{t("You aren't part of an organization.")} <Link to="/app/organization" className="font-semibold text-hakio-blue-dark underline">{t("Check invitations")}</Link></p> : (
            <ul className="divide-y divide-line">{user.organizations.map((o) => <li key={o.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"><span><span className="font-semibold text-navy-900">{o.name}</span> <span className="text-muted">· {o.role_name}</span></span><StatusBadge status={o.verification_status} /></li>)}</ul>)}
          {orgNeedsVerification.length > 0 && <p className="mt-3 text-sm text-muted">{t("Your organization isn't verified yet.")} <Link to="/app/organization" className="font-semibold text-hakio-blue-dark underline">{t("Request verification")}</Link></p>}
        </Card>
        <Card title={t("Products")} className="sm:col-span-2 xl:col-span-3"><div className="grid gap-4 md:grid-cols-[1fr_auto] md:items-center"><div><p className="text-sm leading-6 text-muted">{t("Register a laptop or smartphone to give it a permanent HAKIO ID, passport and QR code. Identity, authenticity, ownership and security are tracked separately.")}</p><div className="mt-4 flex flex-wrap gap-4 text-sm font-bold"><Link to="/app/products/new" className="text-hakio-blue-dark">{t("Register a product")}</Link><Link to="/app/products" className="text-hakio-blue-dark">{t("My products")}</Link><Link to="/marketplace" className="text-hakio-blue-dark">{t("Marketplace")}</Link></div></div><img src="/images/smartphone.webp" alt={t("Smartphone")} className="hidden h-28 w-40 rounded-xl object-cover md:block"/></div></Card>
      </div>
    </div>
  );
}
