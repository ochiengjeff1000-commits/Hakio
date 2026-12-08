import { StatusBadge } from "./ui";
import { tt, useT } from "../i18n";
import type { Statuses } from "../types";

const SECURITY: Record<string, string> = {
  CLEAR: "VERIFIED", NOTICE: "PENDING", RECOVERED: "ACTIVE", THEFT_CONFIRMED: "REJECTED", UNDER_REVIEW: "PENDING", REPORTED_LOST: "PENDING", REPORTED_STOLEN: "REJECTED", DISPUTED: "PENDING",
};
// Every status word is its own phrase so it can be translated; none of them reads as a blanket "verified".
const WORDS: Record<string, string> = {
  UNVERIFIED: tt("Unverified"), PENDING_REVIEW: tt("Pending review"), VERIFIED: tt("Verified"), REJECTED: tt("Rejected"),
  NOT_ASSESSED: tt("Not assessed"), AUTHENTIC: tt("Assessed authentic"), COUNTERFEIT: tt("Assessed counterfeit"), INCONCLUSIVE: tt("Inconclusive"),
  CLAIMED: tt("Claimed"), NONE: tt("None"), ENDED: tt("Ended"),
  CLEAR: tt("Clear"), NOTICE: tt("Open security notice"), RECOVERED: tt("Recovered"), THEFT_CONFIRMED: tt("Theft confirmed"), UNDER_REVIEW: tt("Under review"),
  REPORTED_LOST: tt("Reported lost"), REPORTED_STOLEN: tt("Reported stolen"), DISPUTED: tt("Disputed"),
};
const ROWS: [keyof Statuses, string, string][] = [
  ["identity", tt("Product identity"), tt("Which device this record refers to")],
  ["authenticity", tt("Authenticity"), tt("Genuine vs counterfeit: only if an inspector examined it")],
  ["ownership", tt("Ownership"), tt("Who holds it; a claim isn't proof until verified")],
  ["security", tt("Security"), tt("Lost, stolen, disputed or clear")],
];

/** Four independent statuses, always shown separately and never collapsed into one badge. */
export function StatusGrid({ s, compact }: { s: Statuses; compact?: boolean }) {
  const t = useT();
  const word = (k: keyof Statuses) => {
    const v = String(s[k]);
    if (k === "identity" && v === "VERIFIED") return t("Identity verified");
    if (k === "ownership" && v === "VERIFIED") return t("Ownership verified");
    return t(WORDS[v] ?? v);
  };
  return (
    <dl className={compact ? "flex flex-wrap gap-x-4 gap-y-1.5" : "grid gap-3 sm:grid-cols-2"}>
      {ROWS.map(([k, label, hint]) => (
        <div key={k} className={compact ? "flex items-center gap-1.5 text-xs" : "rounded-lg border border-line bg-white p-3"}>
          <dt className={compact ? "text-muted" : "text-xs font-bold uppercase tracking-wide text-muted"}>{t(label)}</dt>
          <dd className={compact ? "" : "mt-1"}>
            <StatusBadge status={k === "security" ? SECURITY[s.security] ?? "PENDING" : k === "ownership" ? (s.ownership === "CLAIMED" ? "PENDING" : s.ownership) : k === "authenticity" ? (s.authenticity === "AUTHENTIC" ? "VERIFIED" : s.authenticity === "COUNTERFEIT" ? "REJECTED" : "NOT_STARTED") : s[k] ?? "NOT_STARTED"} label={word(k)} />
            {!compact && <p className="mt-1 text-xs text-muted">{k === "security" && s.security_message ? s.security_message : t(hint)}</p>}
          </dd>
        </div>
      ))}
    </dl>
  );
}
