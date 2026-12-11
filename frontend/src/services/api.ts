import { tr } from "../i18n";
import type { AuthPayload } from "../types";

export class ApiError extends Error {
  status: number; code: string; details: Record<string, unknown>;
  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message); this.status = status; this.code = code; this.details = details;
  }
  /** Field errors from DRF: {field: ["msg"]} -> {field: "msg"} */
  get fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {};
    if (this.code !== "validation_error") return out;
    for (const [k, v] of Object.entries(this.details)) out[k] = Array.isArray(v) ? String(v[0]) : String(v);
    return out;
  }
}

export const API_ORIGIN = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
export const API_BASE = `${API_ORIGIN}/api/v1`;
const BASE = API_BASE;
let accessToken: string | null = null;
let refreshing: Promise<AuthPayload | null> | null = null;
let onSessionLost: (() => void) | null = null;

export const setAccessToken = (t: string | null) => { accessToken = t; };
export const getAccessToken = () => accessToken;
export const setSessionLostHandler = (fn: (() => void) | null) => { onSessionLost = fn; };

async function parse(res: Response) {
  const text = await res.text();
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { /* non-JSON error page */ }
  if (!res.ok) {
    const e = data?.error;
    throw new ApiError(res.status, e?.code ?? "error", e?.message ?? tr("Something went wrong. Please try again."), e?.details ?? {});
  }
  return data;
}

/** One refresh at a time (React StrictMode and parallel tabs would otherwise trip token-reuse detection). */
export function refreshSession(): Promise<AuthPayload | null> {
  if (!refreshing) {
    refreshing = fetch(`${BASE}/auth/refresh/`, { method: "POST", credentials: "include", headers: { "X-HAKIO-Client": "web" } })
      .then(async (res) => {
        if (!res.ok) { accessToken = null; return null; }
        const data = (await res.json()) as AuthPayload;
        accessToken = data.access;
        return data;
      })
      .catch(() => null)
      .finally(() => { refreshing = null; });
  }
  return refreshing;
}

export async function request<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData; auth?: boolean; headers?: Record<string, string> } = {}): Promise<T> {
  const { method = "GET", body, form, auth = true, headers: extra = {} } = opts;
  const send = () => {
    const headers: Record<string, string> = { "X-HAKIO-Client": "web", ...extra };
    if (!form && body !== undefined) headers["Content-Type"] = "application/json";
    if (auth && accessToken) headers.Authorization = `Bearer ${accessToken}`;
    return fetch(`${BASE}${path}`, { method, headers, credentials: "include", body: form ?? (body !== undefined ? JSON.stringify(body) : undefined) });
  };
  let res = await send();
  if (res.status === 401 && auth) {
    const fresh = await refreshSession();
    if (fresh) res = await send();
    else { onSessionLost?.(); }
  }
  return parse(res);
}

export async function requestBlob(path: string): Promise<Blob> {
  const send = () => fetch(`${BASE}${path}`, { credentials: "include", headers: { "X-HAKIO-Client": "web", ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}) } });
  let res = await send();
  if (res.status === 401 && (await refreshSession())) res = await send();
  if (!res.ok) throw new ApiError(res.status, "error", tr("We couldn't open that file."));
  return res.blob();
}

export const api = {
  postForm: <T = any>(p: string, form: FormData) => request<T>(p, { method: "POST", form }),
  get: <T = any>(p: string) => request<T>(p),
  post: <T = any>(p: string, body?: unknown, auth = true) => request<T>(p, { method: "POST", body: body ?? {}, auth }),
  patch: <T = any>(p: string, body: unknown) => request<T>(p, { method: "PATCH", body }),
  patchForm: <T = any>(p: string, form: FormData) => request<T>(p, { method: "PATCH", form }),
  del: <T = any>(p: string) => request<T>(p, { method: "DELETE" }),
};
