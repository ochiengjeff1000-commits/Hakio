import { useT, tr, tt } from "../i18n";
import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Alert, Button, Card, EmptyState, PageHeader, SelectField, Spinner, StatusBadge, TextField } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { ApiError, api } from "../services/api";
import type { Member, Organization } from "../types";

const ROLE_OPTIONS = [
  { value: "admin", label: tt("Organization Administrator") }, { value: "manager", label: tt("Organization Manager") }, { value: "employee", label: tt("Organization Employee") },
];
const msgOf = (x: unknown) => (x instanceof ApiError ? x.message : tr("We couldn't reach HAKIO. Try again."));

function Invitations({ onChange }: { onChange: () => void }) { const t = useT();
  const [rows, setRows] = useState<{ id: string; organization: string; role: string }[]>([]);
  const [err, setErr] = useState("");
  const load = useCallback(() => api.get("/organizations/invitations/").then(setRows).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);
  if (!rows.length) return null;
  const respond = async (id: string, accept: boolean) => { try { await api.post(`/organizations/invitations/${id}/respond/`, { accept }); await load(); onChange(); } catch (x) { setErr(msgOf(x)); } };
  return (
    <Card title={t("Invitations")} description={t("Accepting gives you access to that organization with the role shown.")}>
      {err && <Alert kind="error">{err}</Alert>}
      <ul className="divide-y divide-line">{rows.map((r) => (
        <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"><span><b className="text-navy-900">{r.organization}</b> · {r.role}</span>
          <span className="flex gap-2"><Button onClick={() => respond(r.id, true)}>{t("Accept")}</Button><Button variant="secondary" onClick={() => respond(r.id, false)}>{t("Decline")}</Button></span></li>))}</ul>
    </Card>
  );
}

function Members({ org }: { org: Organization }) { const t = useT();
  const [members, setMembers] = useState<Member[] | null>(null);
  const [f, setF] = useState({ identifier: "", role: "employee", job_title: "" });
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const canView = org.my_permissions?.includes("org.members.view");
  const canManage = org.my_permissions?.includes("org.members.manage");
  const load = useCallback(() => { if (canView) api.get<Member[]>(`/organizations/${org.id}/members/`).then(setMembers).catch(() => setMembers([])); }, [org.id, canView]);
  useEffect(() => { load(); }, [load]);
  if (!canView) return <Card title={t("Team")}><p className="text-sm text-muted">{t("Your role can't view the member list.")}</p></Card>;
  async function invite(e: FormEvent) {
    e.preventDefault(); setMsg(null);
    if (!f.identifier.trim()) return setMsg({ kind: "error", text: tr("Enter the person's HAKIO username or email.") });
    try { const r = await api.post(`/organizations/${org.id}/members/`, f); setMsg({ kind: "success", text: r.detail }); setF({ ...f, identifier: "", job_title: "" }); load(); } catch (x) { setMsg({ kind: "error", text: msgOf(x) }); }
  }
  const act = async (fn: () => Promise<unknown>) => { try { await fn(); load(); } catch (x) { setMsg({ kind: "error", text: msgOf(x) }); } };
  return (
    <Card title={t("Team")} description={t("Everyone signs in with their own account. Invite people who already have a HAKIO account.")}>
      {msg && <div className="mb-4"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      {!members ? <Spinner /> : (
        <ul className="divide-y divide-line">{members.map((m) => (
          <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
            <div><p className="font-semibold text-navy-900">{m.name} <span className="font-normal text-muted">@{m.username}</span></p><p className="text-xs text-muted">{m.role_name}{m.job_title ? ` · ${m.job_title}` : ""}{m.status === "INVITED" ? " · invitation pending" : ""}</p></div>
            {canManage && m.role !== "owner" && (
              <span className="flex items-center gap-2">
                <select aria-label={t("Role for {name}", { name: m.username })} value={m.role} onChange={(e) => act(() => api.patch(`/organizations/${org.id}/members/${m.id}/`, { role: e.target.value }))} className="rounded-lg border border-line bg-white px-2 py-1.5 text-xs">
                  {ROLE_OPTIONS.map((o) => <option key={o.value} value={o.value}>{t(o.label)}</option>)}</select>
                <Button variant="ghost" onClick={() => act(() => api.del(`/organizations/${org.id}/members/${m.id}/`))}>{t("Remove")}</Button>
              </span>)}
          </li>))}</ul>)}
      {canManage && (
        <form onSubmit={invite} noValidate className="mt-5 space-y-3 border-t border-line pt-5">
          <p className="text-sm font-bold text-navy-900">{t("Invite a colleague")}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label={t("Username or email")} value={f.identifier} onChange={(e) => setF({ ...f, identifier: e.target.value })} />
            <SelectField label={t("Role")} value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })} options={ROLE_OPTIONS.map((o) => ({ ...o, label: t(o.label) }))} />
          </div>
          <TextField label={t("Job title")} optional value={f.job_title} onChange={(e) => setF({ ...f, job_title: e.target.value })} />
          <Button type="submit">{t("Send invitation")}</Button>
        </form>)}
    </Card>
  );
}

function VerificationCard({ org, onChange }: { org: Organization; onChange: () => void }) { const t = useT();
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const can = org.my_permissions?.includes("org.verification.submit");
  const open = ["PENDING", "UNDER_REVIEW", "VERIFIED"].includes(org.verification_status);
  return (
    <Card title={t("Organization verification")} description={t("A HAKIO reviewer checks your organization's details. Registering alone doesn't verify it.")}>
      <div className="mb-3 flex items-center gap-2 text-sm"><span className="text-muted">{t("Status")}</span><StatusBadge status={org.verification_status} /></div>
      {msg && <div className="mb-3"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      {org.verification_status === "REJECTED" && <div className="mb-3"><Alert kind="warning">{t("The last review wasn't approved. Update your details if needed, then submit again.")}</Alert></div>}
      {can && !open ? (
        <div className="space-y-3"><TextField label={t("Note for the reviewer")} optional value={note} onChange={(e) => setNote(e.target.value)} hint={t("Document upload isn't available yet. Reviewers may contact your business email.")} />
          <Button onClick={async () => { try { await api.post(`/organizations/${org.id}/verification/`, { note }); setMsg({ kind: "success", text: tr("Submitted for review.") }); onChange(); } catch (x) { setMsg({ kind: "error", text: msgOf(x) }); } }}>{t("Request verification")}</Button></div>
      ) : !can ? <p className="text-sm text-muted">{t("Only owners and administrators can request verification.")}</p> : null}
    </Card>
  );
}

export default function OrganizationPage() { const t = useT();
  const { user, reload } = useAuth();
  const [orgId, setOrgId] = useState(user?.organizations[0]?.id ?? "");
  const [org, setOrg] = useState<Organization | null>(null);
  const [err, setErr] = useState(false);
  const load = useCallback(() => { if (orgId) api.get<Organization>(`/organizations/${orgId}/`).then(setOrg).catch(() => setErr(true)); }, [orgId]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (!orgId && user?.organizations[0]) setOrgId(user.organizations[0].id); }, [user, orgId]);
  if (!user) return null;
  return (
    <>
      <PageHeader title={t("Organization")}>{t("Manage your organization's details, team and verification.")}</PageHeader>
      <div className="space-y-4">
        <Invitations onChange={() => { reload(); }} />
        {!user.organizations.length ? <EmptyState title={t("You're not part of an organization")}>{t("Organizations invite people who already have a HAKIO account. Ask your administrator to invite your username. To register an organization, create a separate business account.")}</EmptyState>
          : err ? <Alert kind="error">{t("We couldn't load this organization.")}</Alert> : !org ? <Spinner /> : (
          <>
            {user.organizations.length > 1 && <SelectField label={t("Organization")} value={orgId} onChange={(e) => { setOrg(null); setOrgId(e.target.value); }} options={user.organizations.map((o) => ({ value: o.id, label: o.name }))} />}
            <Card title={org.legal_name} description={`${org.trading_name ? `${t("Trading as {name}", { name: org.trading_name })} · ` : ""}${t("Your role: {role}", { role: user.organizations.find((o) => o.id === org.id)?.role_name ?? "" })}`}>
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                {[[tr("Type"), org.org_type.replace(/_/g, " ").toLowerCase()], [tr("Country"), org.country], [tr("Registration number"), org.registration_number || tr("Not provided")], [tr("Business email"), org.email], [tr("Phone"), org.phone], [tr("Website"), org.website || tr("Not provided")]].map(([k, v]) => (
                  <div key={k}><dt className="text-xs text-muted">{k}</dt><dd className="font-semibold text-navy-900">{v}</dd></div>))}
                <div className="sm:col-span-2"><dt className="text-xs text-muted">{t("Address")}</dt><dd className="font-semibold text-navy-900">{org.address}</dd></div>
              </dl>
              <p className="mt-3 text-xs text-muted">{t("Legal name, type, country and registration number can only be changed through HAKIO support, so verified details can't be swapped silently.")}</p>
            </Card>
            <Members org={org} />
            <VerificationCard org={org} onChange={() => { load(); reload(); }} />
          </>)}
      </div>
    </>
  );
}
