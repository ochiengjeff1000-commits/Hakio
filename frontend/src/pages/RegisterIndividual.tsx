import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AuthCard } from "../layouts/PublicLayout";
import { Alert, Button, CheckField, PasswordMeter, SelectField, TextField } from "../components/ui";
import { useMeta } from "../hooks/useMeta";
import { ApiError, request } from "../services/api";
import { emailOk, phoneError, usernameError, checkPassword } from "../utils/validation";
import { useI18n, useT, tr } from "../i18n";

export function RegisterChoice() { const t = useT();
  return (
    <AuthCard title={t("Create your HAKIO account")} subtitle={t("Choose the account that fits. Both use the same secure sign-in.")} wide>
      <div className="grid gap-4 sm:grid-cols-2">
        {[
          ["/register/individual", tr("Individual"), tr("For people who own, buy or sell laptops and smartphones.")],
          ["/register/business", tr("Business or organization"), tr("For manufacturers, retailers, importers, repair centres, institutions and other teams. Staff each get their own login.")],
        ].map(([to, t, d]) => (
          <Link key={to} to={to} className="rounded-xl border border-line p-5 transition-colors hover:border-hakio-blue hover:bg-navy-50">
            <p className="text-lg font-bold text-navy-900">{t}</p><p className="mt-1 text-sm text-muted">{d}</p>
          </Link>
        ))}
      </div>
      <p className="mt-6 text-sm text-muted">{t("Already have an account?")} <Link className="font-semibold text-hakio-blue-dark underline" to="/login">{t("Sign in")}</Link></p>
    </AuthCard>
  );
}

const EMPTY = { first_name: "", last_name: "", username: "", email: "", password: "", password_confirm: "", country: "", phone: "", preferred_language: "en", accept_terms: false, accept_privacy: false };

export function validateIndividual(f: typeof EMPTY): Record<string, string> {
  const e: Record<string, string> = {};
  if (!f.first_name.trim()) e.first_name = tr("Enter your first name.");
  if (!f.last_name.trim()) e.last_name = tr("Enter your last name.");
  const u = usernameError(f.username); if (u) e.username = u;
  if (!emailOk(f.email)) e.email = tr("Enter a valid email address.");
  if (checkPassword(f.password).rules[0].ok === false) e.password = tr("Use at least 10 characters.");
  else if (checkPassword(f.password).score < 3) e.password = tr("Make it stronger: mix letters, numbers and a symbol.");
  if (f.password_confirm !== f.password) e.password_confirm = tr("Passwords don't match.");
  if (!f.country) e.country = tr("Choose your country of residence.");
  const p = phoneError(f.phone); if (p) e.phone = p;
  if (!f.accept_terms) e.accept_terms = tr("You must accept the Terms of Service.");
  if (!f.accept_privacy) e.accept_privacy = tr("You must accept the Privacy Policy.");
  return e;
}

export function RegisterIndividual() {
  const t = useT();
  const nav = useNavigate();
  const { meta } = useMeta();
  const { lang, languages: languagesList } = useI18n();
  const [f, setF] = useState({ ...EMPTY, preferred_language: lang });
  const [photo, setPhoto] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof EMPTY) => (e: { target: { value: string; checked?: boolean; type?: string } }) =>
    setF((s) => ({ ...s, [k]: e.target.type === "checkbox" ? !!e.target.checked : e.target.value }));

  async function submit(ev: FormEvent) {
    ev.preventDefault(); setFormError("");
    const v = validateIndividual(f); setErrors(v);
    if (Object.keys(v).length) return;
    setBusy(true);
    try {
      let res: any;
      if (photo) {
        const form = new FormData();
        Object.entries(f).forEach(([k, val]) => form.append(k, String(val)));
        form.append("photo", photo);
        res = await request("/auth/register/individual/", { method: "POST", form, auth: false });
      } else res = await request("/auth/register/individual/", { method: "POST", body: f, auth: false });
      nav("/verify-email", { state: { email: res.email, cooldown: res.cooldown_seconds } });
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.code === "email_delivery_failed") return nav("/verify-email", { state: { email: err.details.email ?? f.email, deliveryFailed: true } });
        setErrors(err.fieldErrors);
        if (err.code !== "validation_error") setFormError(err.message);
      } else setFormError(tr("We couldn't reach HAKIO. Check your connection and try again."));
    } finally { setBusy(false); }
  }

  return (
    <AuthCard title={t("Create your personal account")} subtitle={t("You'll confirm your email with a 6-digit code. No ID documents needed.")} wide>
      <form onSubmit={submit} noValidate className="space-y-5">
        {formError && <Alert kind="error">{formError}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t("First name")} autoComplete="given-name" value={f.first_name} onChange={set("first_name")} error={errors.first_name} />
          <TextField label={t("Last name")} autoComplete="family-name" value={f.last_name} onChange={set("last_name")} error={errors.last_name} />
        </div>
        <TextField label={t("Username")} autoComplete="username" value={f.username} onChange={set("username")} error={errors.username} hint={t("Public and unique. You can sign in with it.")} />
        <TextField label={t("Email address")} type="email" autoComplete="email" value={f.email} onChange={set("email")} error={errors.email} />
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <TextField label={t("Password")} type="password" autoComplete="new-password" value={f.password} onChange={set("password")} error={errors.password} />
            <PasswordMeter value={f.password} />
          </div>
          <TextField label={t("Confirm password")} type="password" autoComplete="new-password" value={f.password_confirm} onChange={set("password_confirm")} error={errors.password_confirm} />
        </div>
        <SelectField label={t("Country of residence")} value={f.country} onChange={set("country")} error={errors.country} placeholder={t("Select your country")} options={meta.countries.map((c) => ({ value: c.code, label: c.name }))} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label={t("Phone number")} optional type="tel" autoComplete="tel" value={f.phone} onChange={set("phone")} error={errors.phone} hint={t("For contact only. It isn't verified.")} />
          <SelectField label={t("Preferred language")} optional value={f.preferred_language} onChange={set("preferred_language")} options={(languagesList.length ? languagesList : meta.languages).map((l) => ({ value: l.code, label: l.name }))} />
        </div>
        <TextField label={t("Profile photo")} optional type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} error={errors.photo} hint={t("JPEG, PNG or WebP, up to 2 MB.")} />
        <div className="space-y-3">
          <CheckField checked={f.accept_terms} onChange={set("accept_terms")} error={errors.accept_terms} label={<>{t("I accept the")} <a href="/legal/terms" className="font-semibold text-hakio-blue-dark underline">{t("Terms of Service")}</a></>} />
          <CheckField checked={f.accept_privacy} onChange={set("accept_privacy")} error={errors.accept_privacy} label={<>{t("I accept the")} <a href="/legal/privacy" className="font-semibold text-hakio-blue-dark underline">{t("Privacy Policy")}</a></>} />
        </div>
        <Button type="submit" full loading={busy}>{t("Create account")}</Button>
        <p className="text-center text-sm text-muted">{t("Already registered?")} <Link className="font-semibold text-hakio-blue-dark underline" to="/login">{t("Sign in")}</Link></p>
      </form>
    </AuthCard>
  );
}
