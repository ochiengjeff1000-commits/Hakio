import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AuthCard } from "../layouts/PublicLayout";
import { Alert, Button, CheckField, PasswordMeter, SelectField, TextField } from "../components/ui";
import { useMeta } from "../hooks/useMeta";
import { ApiError, api } from "../services/api";
import { checkPassword, emailOk, phoneError, usernameError } from "../utils/validation";

const NO_NUMBER_NEEDED = ["EDUCATIONAL", "GOVERNMENT", "OTHER"];
const EMPTY = { legal_name: "", trading_name: "", org_type: "", country: "", registration_number: "", email: "", phone: "", address: "", website: "",
  first_name: "", last_name: "", position: "", username: "", password: "", password_confirm: "", accept_terms: false, accept_privacy: false };

export function validateBusiness(f: typeof EMPTY): Record<string, string> {
  const e: Record<string, string> = {};
  if (!f.legal_name.trim()) e.legal_name = "Enter the registered organization name.";
  if (!f.org_type) e.org_type = "Choose an organization type.";
  if (!f.country) e.country = "Choose the country of registration.";
  if (f.org_type && !NO_NUMBER_NEEDED.includes(f.org_type) && !f.registration_number.trim()) e.registration_number = "A registration number is required for this organization type.";
  if (!emailOk(f.email)) e.email = "Enter a valid business email.";
  if (!f.phone.trim()) e.phone = "Enter a business phone number."; else { const p = phoneError(f.phone); if (p) e.phone = p; }
  if (!f.address.trim()) e.address = "Enter the business address.";
  if (f.website && !/^https?:\/\/.+\..+/.test(f.website.trim())) e.website = "Start with https://, for example https://example.com.";
  if (!f.first_name.trim()) e.first_name = "Enter the representative's first name.";
  if (!f.last_name.trim()) e.last_name = "Enter the representative's last name.";
  if (!f.position.trim()) e.position = "Enter the representative's position.";
  const u = usernameError(f.username); if (u) e.username = u;
  if (f.password.length < 10) e.password = "Use at least 10 characters."; else if (checkPassword(f.password).score < 3) e.password = "Make it stronger: mix letters, numbers and a symbol.";
  if (f.password_confirm !== f.password) e.password_confirm = "Passwords don't match.";
  if (!f.accept_terms) e.accept_terms = "You must accept the Terms of Service.";
  if (!f.accept_privacy) e.accept_privacy = "You must accept the Privacy Policy.";
  return e;
}

export default function RegisterBusiness() {
  const nav = useNavigate();
  const { meta } = useMeta();
  const [f, setF] = useState(EMPTY);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string; checked?: boolean; type?: string } }) =>
    setF((s) => ({ ...s, [k]: e.target.type === "checkbox" ? !!e.target.checked : e.target.value }));

  async function submit(ev: FormEvent) {
    ev.preventDefault(); setFormError("");
    const v = validateBusiness(f); setErrors(v);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const res = await api.post("/auth/register/business/", f, false);
      nav("/verify-email", { state: { email: res.email, cooldown: res.cooldown_seconds } });
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "email_delivery_failed") return nav("/verify-email", { state: { email: err.details.email ?? f.email, deliveryFailed: true } });
        setErrors(err.fieldErrors);
        if (err.code !== "validation_error") setFormError(err.message);
      } else setFormError("We couldn't reach HAKIO. Check your connection and try again.");
    } finally { setBusy(false); }
  }

  return (
    <AuthCard title="Register your organization" subtitle="Registering creates the account. Verifying the organization is a separate review you can request afterwards." wide>
      <form onSubmit={submit} noValidate className="space-y-8">
        {formError && <Alert kind="error">{formError}</Alert>}
        <fieldset className="space-y-4">
          <legend className="mb-1 text-sm font-bold text-navy-900">Organization</legend>
          <TextField label="Registered organization name" value={f.legal_name} onChange={set("legal_name")} error={errors.legal_name} />
          <TextField label="Trading name" optional value={f.trading_name} onChange={set("trading_name")} error={errors.trading_name} />
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField label="Organization type" value={f.org_type} onChange={set("org_type")} error={errors.org_type} placeholder="Select a type" options={meta.organization_types.map((t) => ({ value: t.value, label: t.label }))} />
            <SelectField label="Country of registration" value={f.country} onChange={set("country")} error={errors.country} placeholder="Select a country" options={meta.countries.map((c) => ({ value: c.code, label: c.name }))} />
          </div>
          <TextField label="Business registration number" optional={NO_NUMBER_NEEDED.includes(f.org_type)} value={f.registration_number} onChange={set("registration_number")} error={errors.registration_number} />
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label="Business email" type="email" autoComplete="email" value={f.email} onChange={set("email")} error={errors.email} hint="Used to sign in and receive your verification code." />
            <TextField label="Business phone" type="tel" value={f.phone} onChange={set("phone")} error={errors.phone} />
          </div>
          <TextField label="Business address" value={f.address} onChange={set("address")} error={errors.address} />
          <TextField label="Website" optional type="url" placeholder="https://" value={f.website} onChange={set("website")} error={errors.website} />
        </fieldset>
        <fieldset className="space-y-4">
          <legend className="mb-1 text-sm font-bold text-navy-900">Authorized representative</legend>
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label="First name" autoComplete="given-name" value={f.first_name} onChange={set("first_name")} error={errors.first_name} />
            <TextField label="Last name" autoComplete="family-name" value={f.last_name} onChange={set("last_name")} error={errors.last_name} />
          </div>
          <TextField label="Position" value={f.position} onChange={set("position")} error={errors.position} />
        </fieldset>
        <fieldset className="space-y-4">
          <legend className="mb-1 text-sm font-bold text-navy-900">Sign-in details</legend>
          <TextField label="Account username" autoComplete="username" value={f.username} onChange={set("username")} error={errors.username} />
          <div className="grid gap-4 sm:grid-cols-2">
            <div><TextField label="Password" type="password" autoComplete="new-password" value={f.password} onChange={set("password")} error={errors.password} /><PasswordMeter value={f.password} /></div>
            <TextField label="Confirm password" type="password" autoComplete="new-password" value={f.password_confirm} onChange={set("password_confirm")} error={errors.password_confirm} />
          </div>
          <p className="text-xs text-muted">Colleagues join later with their own logins. Never share this one.</p>
        </fieldset>
        <div className="space-y-3">
          <CheckField checked={f.accept_terms} onChange={set("accept_terms")} error={errors.accept_terms} label={<>I accept the <a href="/legal/terms" className="font-semibold text-hakio-blue-dark underline">Terms of Service</a> and organization terms</>} />
          <CheckField checked={f.accept_privacy} onChange={set("accept_privacy")} error={errors.accept_privacy} label={<>I accept the <a href="/legal/privacy" className="font-semibold text-hakio-blue-dark underline">Privacy Policy</a></>} />
        </div>
        <Button type="submit" full loading={busy}>Register organization</Button>
        <p className="text-center text-sm text-muted">Already registered? <Link className="font-semibold text-hakio-blue-dark underline" to="/login">Sign in</Link></p>
      </form>
    </AuthCard>
  );
}
