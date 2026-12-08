import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AuthCard } from "../layouts/PublicLayout";
import { Alert, Button, OtpInput, TextField } from "../components/ui";
import { ApiError, api } from "../services/api";
import { emailOk } from "../utils/validation";

export default function Recover() {
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function request(e: FormEvent) {
    e.preventDefault(); setErr("");
    if (!emailOk(email)) return setErr("Enter a valid email address.");
    setBusy(true);
    try { await api.post("/auth/recover/request/", { email: email.trim() }, false); setSent(true); }
    catch (x) { setErr(x instanceof ApiError ? x.message : "We couldn't reach HAKIO."); } finally { setBusy(false); }
  }
  async function confirm(value: string) {
    if (value.length !== 6) return;
    setBusy(true); setErr("");
    try { await api.post("/auth/recover/confirm/", { email: email.trim(), code: value }, false); nav("/login", { state: { notice: "Account reactivated. Sign in to continue." } }); }
    catch (x) { setCode(""); setErr(x instanceof ApiError ? x.message : "We couldn't verify that code."); } finally { setBusy(false); }
  }
  return (
    <AuthCard title="Recover your account" subtitle="Accounts you deactivated yourself can be reactivated with an email code.">
      {!sent ? (
        <form onSubmit={request} noValidate className="space-y-4">
          {err && <Alert kind="error">{err}</Alert>}
          <TextField label="Email address" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <Button type="submit" full loading={busy}>Send code</Button>
          <p className="text-center text-sm"><Link to="/login" className="font-semibold text-hakio-blue-dark underline">Back to sign in</Link></p>
        </form>
      ) : (
        <div className="space-y-4">
          <Alert kind="info">If that address belongs to an account you deactivated, we sent a code.</Alert>
          {err && <Alert kind="error">{err}</Alert>}
          <OtpInput value={code} onChange={setCode} onComplete={confirm} disabled={busy} error={!!err} />
        </div>
      )}
    </AuthCard>
  );
}
