import { useT, tr } from "../i18n";
import { useState } from "react";
import type { FormEvent } from "react";
import { Alert, Button, Card, PageHeader, SelectField, TextField } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useMeta } from "../hooks/useMeta";
import { ApiError, api } from "../services/api";
import type { Me } from "../types";
import { phoneError } from "../utils/validation";

export default function Profile() { const t = useT();
  const { user, setUser } = useAuth();
  const { meta } = useMeta();
  const [f, setF] = useState({ first_name: user?.first_name ?? "", last_name: user?.last_name ?? "", country: user?.profile?.country ?? "", phone: user?.profile?.phone ?? "", preferred_language: user?.profile?.preferred_language ?? "en" });
  const [photo, setPhoto] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  if (!user) return null;
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  async function save(e: FormEvent) {
    e.preventDefault(); setMsg(null);
    const v: Record<string, string> = {};
    if (!f.first_name.trim()) v.first_name = tr("Enter your first name.");
    if (!f.last_name.trim()) v.last_name = tr("Enter your last name.");
    const p = phoneError(f.phone); if (p) v.phone = p;
    setErrors(v); if (Object.keys(v).length) return;
    setBusy(true);
    try {
      const form = new FormData(); Object.entries(f).forEach(([k, val]) => form.append(k, val)); if (photo) form.append("photo", photo);
      setUser(await api.patchForm<Me>("/account/profile/", form)); setPhoto(null); setMsg({ kind: "success", text: tr("Profile saved.") });
    } catch (x) { if (x instanceof ApiError) { setErrors(x.fieldErrors); setMsg({ kind: "error", text: x.code === "validation_error" ? tr("Please correct the highlighted fields.") : x.message }); } else setMsg({ kind: "error", text: tr("We couldn't save your profile.") }); }
    finally { setBusy(false); }
  }
  async function removePhoto() { const form = new FormData(); form.append("remove_photo", "true"); setUser(await api.patchForm<Me>("/account/profile/", form)); }

  return (
    <>
      <PageHeader title={t("Profile")}>{t("Your username and email are changed in Security settings.")}</PageHeader>
      <Card>
        <form onSubmit={save} noValidate className="space-y-5">
          {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
          <div className="flex items-center gap-4">
            {user.profile?.photo_url ? <img src={user.profile.photo_url} alt={t("Your profile")} className="h-16 w-16 rounded-full object-cover" /> : <div aria-hidden className="grid h-16 w-16 place-items-center rounded-full bg-navy-900 text-xl font-bold text-white">{user.first_name[0]}{user.last_name[0]}</div>}
            <div><p className="font-bold text-navy-900">@{user.username}</p><p className="text-sm text-muted">{user.email}</p>{user.profile?.photo_url && <button type="button" onClick={removePhoto} className="mt-1 text-xs font-semibold text-danger underline">{t("Remove photo")}</button>}</div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label={t("First name")} value={f.first_name} onChange={set("first_name")} error={errors.first_name} />
            <TextField label={t("Last name")} value={f.last_name} onChange={set("last_name")} error={errors.last_name} />
          </div>
          <SelectField label={t("Country of residence")} value={f.country} onChange={set("country")} error={errors.country} options={meta.countries.map((c) => ({ value: c.code, label: c.name }))} />
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label={t("Phone number")} optional type="tel" value={f.phone} onChange={set("phone")} error={errors.phone} hint={t("For contact only. It isn't verified.")} />
            <SelectField label={t("Preferred language")} value={f.preferred_language} onChange={set("preferred_language")} options={meta.languages.map((l) => ({ value: l.code, label: l.name }))} />
          </div>
          <TextField label={t("New profile photo")} optional type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} error={errors.photo} hint={t("JPEG, PNG or WebP, up to 2 MB.")} />
          <Button type="submit" loading={busy}>{t("Save changes")}</Button>
        </form>
      </Card>
    </>
  );
}
