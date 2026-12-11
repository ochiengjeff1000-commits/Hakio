import { useT, tr } from "../i18n";
import { useEffect, useState } from "react";
import { Alert, Card, PageHeader, Spinner, StatusBadge } from "../components/ui";
import { api } from "../services/api";
import type { VerificationOverview } from "../types";
import { formatDate } from "../utils/validation";

export default function VerificationPage() { const t = useT();
  const [v, setV] = useState<VerificationOverview | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => { api.get<VerificationOverview>("/verification/status/").then(setV).catch(() => setErr(true)); }, []);
  if (err) return <Alert kind="error">{t("We couldn't load your verification status. Refresh to try again.")}</Alert>;
  if (!v) return <Spinner />;
  return (
    <>
      <PageHeader title={t("Verification status")}>{t("HAKIO checks different things in different ways. A tick on one never implies another.")}</PageHeader>
      <div className="space-y-4">
        <Card title={t("Email address")} description={t("Confirms you can receive mail at this address. It does not confirm who you are.")}>
          <div className="flex items-center justify-between text-sm"><span>{v.email.address}</span><StatusBadge status={v.email.status} /></div>
          {v.email.verified_at && <p className="mt-1 text-xs text-muted">{t("Confirmed")} {formatDate(v.email.verified_at)}</p>}
        </Card>
        <Card title={t("Phone number")} description={t("Stored for contact only.")}><div className="flex items-center justify-between text-sm"><span>{v.phone.provided ? tr("Number on file") : tr("No number added")}</span><StatusBadge status="NOT_VERIFIED" /></div><p className="mt-1 text-xs text-muted">{v.phone.note}</p></Card>
        <Card title={t("Personal identity")} description={t("Verifying who you are. Asked for only when a specific transaction, business need or legal rule requires it.")}>
          <div className="flex items-center justify-between text-sm"><span>{t("No documents are collected today")}</span><StatusBadge status={v.identity.status} /></div>
        </Card>
        <Card title={t("Organizations")} description={t("Business verification is a separate staff review of an organization's details.")}>
          {v.organizations.length === 0 ? <p className="text-sm text-muted">{t("You aren't part of an organization.")}</p> : <ul className="divide-y divide-line">{v.organizations.map((o) => <li key={o.id} className="flex items-center justify-between py-2 text-sm"><span>{o.name}</span><StatusBadge status={o.status} /></li>)}</ul>}
        </Card>
        <Card title={t("Products")} description={t("Product identity, authenticity, ownership and security status.")}><p className="text-sm text-muted">{v.product.note}</p></Card>
      </div>
    </>
  );
}
