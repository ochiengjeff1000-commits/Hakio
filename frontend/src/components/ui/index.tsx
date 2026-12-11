import { useT } from "../../i18n";
import { forwardRef, useEffect, useId, useRef } from "react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, ClipboardEvent, KeyboardEvent } from "react";
import { Link } from "react-router-dom";
import { checkPassword } from "../../utils/validation";
import { tr, tt } from "../../i18n";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

/** Official HAKIO logo. Shown only on light surfaces, at original proportions (1492x554). */
export function Logo({ className = "h-10", to = "/" }: { className?: string; to?: string | null }) { const t = useT();
  const img = <img src="/hakio-logo.png" alt={t("HAKIO: Know It. Verify It. Own It.")} className={cx("hakio-logo w-auto", className)} width={1492} height={554} />;
  return to ? <Link to={to} aria-label={t("HAKIO home")} className="inline-block">{img}</Link> : img;
}

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" | "accent"; loading?: boolean; full?: boolean };
export function Button({ variant = "primary", loading, full, className, children, disabled, ...rest }: BtnProps) {
  const styles = {
    primary: "bg-navy-900 text-white hover:bg-navy-800",
    accent: "bg-hakio-orange text-navy-950 hover:bg-hakio-orange-dark hover:text-white",
    secondary: "bg-white text-navy-900 border border-line hover:bg-navy-50",
    danger: "bg-danger text-white hover:bg-red-800",
    ghost: "text-navy-900 hover:bg-navy-50",
  }[variant];
  return (
    <button {...rest} disabled={disabled || loading} aria-busy={loading || undefined}
      className={cx("inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-60", styles, full && "w-full", className)}>
      {loading && <Spinner small />}{children}
    </button>
  );
}

export function Spinner({ small, label = "Loading" }: { small?: boolean; label?: string }) {
  return <span role="status" aria-label={label} className={cx("inline-block animate-spin rounded-full border-2 border-current border-t-transparent", small ? "h-4 w-4" : "h-6 w-6")} />;
}

export function FullPageSpinner() { const t = useT();
  return <div className="grid min-h-screen place-items-center text-navy-900"><Spinner label={t("Loading HAKIO")} /></div>;
}

export function Alert({ kind = "info", title, children }: { kind?: "info" | "error" | "success" | "warning"; title?: string; children?: ReactNode }) {
  const s = {
    info: "border-navy-100 bg-navy-50 text-navy-900", error: "border-red-200 bg-red-50 text-red-900",
    success: "border-emerald-200 bg-emerald-50 text-emerald-900", warning: "border-amber-200 bg-amber-50 text-amber-900",
  }[kind];
  return (
    <div role={kind === "error" ? "alert" : "status"} className={cx("rounded-lg border px-4 py-3 text-sm", s)}>
      {title && <p className="font-semibold">{title}</p>}{children && <div className={title ? "mt-0.5" : ""}>{children}</div>}
    </div>
  );
}

export function Card({ title, description, children, className, action }: { title?: string; description?: string; children: ReactNode; className?: string; action?: ReactNode }) {
  return (
    <section className={cx("rounded-xl border border-line bg-white p-5 sm:p-6", className)}>
      {(title || action) && (
        <header className="mb-4 flex items-start justify-between gap-4">
          <div>{title && <h2 className="text-base font-bold text-navy-900">{title}</h2>}{description && <p className="mt-0.5 text-sm text-muted">{description}</p>}</div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

interface FieldProps { label: string; error?: string; hint?: string; children: (id: string, describedBy: string | undefined) => ReactNode; optional?: boolean }
export function Field({ label, error, hint, children, optional }: FieldProps) { const t = useT();
  const id = useId();
  const desc = error ? `${id}-err` : hint ? `${id}-hint` : undefined;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-semibold text-navy-900">
        {label}{optional && <span className="ml-1 font-normal text-muted">{t("(optional)")}</span>}
      </label>
      {children(id, desc)}
      {error ? <p id={`${id}-err`} className="mt-1 text-sm text-danger">{error}</p> : hint ? <p id={`${id}-hint`} className="mt-1 text-xs text-muted">{hint}</p> : null}
    </div>
  );
}
const inputCls = (err?: string) => cx("block w-full rounded-lg border bg-white px-3 py-2.5 text-sm text-ink placeholder:text-slate-400 focus:border-hakio-blue", err ? "border-danger" : "border-line");

type TextProps = Omit<InputHTMLAttributes<HTMLInputElement>, "children"> & { label: string; error?: string; hint?: string; optional?: boolean };
export const TextField = forwardRef<HTMLInputElement, TextProps>(function TextField({ label, error, hint, optional, className, ...rest }, ref) {
  return <Field label={label} error={error} hint={hint} optional={optional}>
    {(id, desc) => <input ref={ref} id={id} aria-invalid={!!error || undefined} aria-describedby={desc} className={cx(inputCls(error), className)} {...rest} />}
  </Field>;
});

type SelProps = SelectHTMLAttributes<HTMLSelectElement> & { label: string; error?: string; hint?: string; optional?: boolean; options: { value: string; label: string }[]; placeholder?: string };
export function SelectField({ label, error, hint, optional, options, placeholder, ...rest }: SelProps) {
  return <Field label={label} error={error} hint={hint} optional={optional}>
    {(id, desc) => (
      <select id={id} aria-invalid={!!error || undefined} aria-describedby={desc} className={inputCls(error)} {...rest}>
        {placeholder && <option value="">{placeholder}</option>}
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    )}
  </Field>;
}

export function CheckField({ label, error, ...rest }: Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & { label: ReactNode; error?: string }) {
  const id = useId();
  return (
    <div>
      <div className="flex items-start gap-2.5">
        <input id={id} type="checkbox" className="mt-0.5 h-4 w-4 rounded border-line accent-navy-900" aria-invalid={!!error || undefined} {...rest} />
        <label htmlFor={id} className="text-sm text-ink">{label}</label>
      </div>
      {error && <p className="mt-1 text-sm text-danger">{error}</p>}
    </div>
  );
}

export function PasswordMeter({ value }: { value: string }) { const t = useT();
  if (!value) return null;
  const c = checkPassword(value);
  const color = ["bg-red-500", "bg-red-500", "bg-amber-500", "bg-hakio-blue", "bg-emerald-600"][c.score];
  return (
    <div className="mt-2" aria-live="polite">
      <div className="flex gap-1" aria-hidden>{[1, 2, 3, 4].map((i) => <span key={i} className={cx("h-1.5 flex-1 rounded", i <= c.score ? color : "bg-navy-100")} />)}</div>
      <p className="mt-1 text-xs text-muted">{t("Strength:")} <span className="font-semibold text-navy-900">{c.label}</span></p>
    </div>
  );
}

const TONES: Record<string, string> = {
  VERIFIED: "bg-emerald-50 text-emerald-800 border-emerald-200", ACTIVE: "bg-emerald-50 text-emerald-800 border-emerald-200",
  PENDING: "bg-amber-50 text-amber-900 border-amber-200", UNDER_REVIEW: "bg-amber-50 text-amber-900 border-amber-200",
  REJECTED: "bg-red-50 text-red-800 border-red-200", SUSPENDED: "bg-red-50 text-red-800 border-red-200",
  EXPIRED: "bg-red-50 text-red-800 border-red-200", NOT_VERIFIED: "bg-slate-100 text-slate-700 border-slate-200",
  NOT_STARTED: "bg-slate-100 text-slate-700 border-slate-200",
};
const STATUS_WORDS: Record<string, string> = {
  VERIFIED: tt("Verified"), ACTIVE: tt("Active"), PENDING: tt("Pending"), UNDER_REVIEW: tt("Under review"), REJECTED: tt("Rejected"),
  SUSPENDED: tt("Suspended"), EXPIRED: tt("Expired"), NOT_VERIFIED: tt("Not verified"), NOT_STARTED: tt("Not started"),
};
export const labelOf = (s: string) => s.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
/** `status` picks the colour; `label` (optional) is the exact words shown. Security "Clear" must never read as "Verified". */
export function StatusBadge({ status, label }: { status: string; label?: string }) {
  return <span className={cx("inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold", TONES[status] ?? TONES.NOT_STARTED)}>{label ?? (STATUS_WORDS[status] ? tr(STATUS_WORDS[status]) : labelOf(status))}</span>;
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-line bg-white px-6 py-10 text-center">
      <p className="font-bold text-navy-900">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-md text-sm text-muted">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="mb-6"><h1 className="text-2xl font-extrabold tracking-tight text-navy-900">{title}</h1>{children && <p className="mt-1 max-w-2xl text-sm text-muted">{children}</p>}</div>;
}

/** Six-box one-time-code input: paste, auto-advance, backspace navigation, mobile numeric keypad, SMS/email autofill. */
export function OtpInput({ value, onChange, length = 6, disabled, error, onComplete }: {
  value: string; onChange: (v: string) => void; length?: number; disabled?: boolean; error?: boolean; onComplete?: (v: string) => void;
}) {
  const refs = useRef<(HTMLInputElement | null)[]>([]);
  const digits = Array.from({ length }, (_, i) => value[i] ?? "");
  useEffect(() => { refs.current[0]?.focus(); }, []);
  const commit = (next: string) => { onChange(next); if (next.length === length) onComplete?.(next); };
  const setAt = (i: number, d: string) => {
    const arr = digits.slice(); arr[i] = d; commit(arr.join("").slice(0, length));
  };
  const onKey = (i: number, e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Backspace" && !digits[i] && i > 0) { refs.current[i - 1]?.focus(); setAt(i - 1, ""); e.preventDefault(); }
    if (e.key === "ArrowLeft" && i > 0) refs.current[i - 1]?.focus();
    if (e.key === "ArrowRight" && i < length - 1) refs.current[i + 1]?.focus();
  };
  const onPaste = (e: ClipboardEvent<HTMLInputElement>) => {
    const pasted = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, length);
    if (!pasted) return;
    e.preventDefault(); commit(pasted); refs.current[Math.min(pasted.length, length - 1)]?.focus();
  };
  return (
    <div role="group" aria-label={`${length}-digit verification code`} className="flex justify-between gap-2 sm:gap-3">
      {digits.map((d, i) => (
        <input key={i} ref={(el) => { refs.current[i] = el; }} value={d} disabled={disabled}
          inputMode="numeric" pattern="[0-9]*" maxLength={1} autoComplete={i === 0 ? "one-time-code" : "off"}
          aria-label={`Digit ${i + 1} of ${length}`} aria-invalid={error || undefined}
          onPaste={onPaste} onKeyDown={(e) => onKey(i, e)}
          onChange={(e) => {
            const v = e.target.value.replace(/\D/g, "");
            if (!v) return setAt(i, "");
            if (v.length > 1) { commit((value.slice(0, i) + v).slice(0, length)); refs.current[Math.min(i + v.length, length - 1)]?.focus(); return; }
            setAt(i, v); if (i < length - 1) refs.current[i + 1]?.focus();
          }}
          className={cx("h-14 w-full min-w-0 rounded-lg border bg-white text-center text-2xl font-bold text-navy-900 focus:border-hakio-blue disabled:opacity-60", error ? "border-danger" : "border-line")} />
      ))}
    </div>
  );
}
