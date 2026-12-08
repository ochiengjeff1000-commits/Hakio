import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { setAccessToken } from "../services/api";
import type { Me } from "../types";

export const ME: Me = {
  id: "1", email: "amina@example.com", username: "amina_o", first_name: "Amina", last_name: "Otieno", account_type: "INDIVIDUAL",
  status: "ACTIVE", email_verified: true, identity_verification: "NOT_STARTED", profile: { country: "KE", phone: "", phone_verified: false, preferred_language: "en", photo_url: null },
  roles: ["consumer"], permissions: [], organizations: [], unread_notifications: 2, date_joined: "2026-01-01T00:00:00Z",
};

type Handler = (url: string, init?: RequestInit) => { status?: number; body?: unknown } | undefined;
export function mockFetch(handler: Handler) {
  const calls: { url: string; init?: RequestInit }[] = [];
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const r = handler(url, init) ?? { status: 404, body: { error: { code: "not_found", message: "nope", details: {} } } };
    const status = r.status ?? 200;
    return new Response(JSON.stringify(r.body ?? {}), { status, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fn);
  return { fn, calls };
}
export const err = (status: number, code: string, message = "msg", details: Record<string, unknown> = {}) => ({ status, body: { error: { code, message, details } } });

function Probe() { const l = useLocation(); return <div data-testid="loc">{l.pathname}</div>; }
export function renderAt(ui: ReactElement, { path = "/", route = path, state }: { path?: string; route?: string; state?: unknown } = {}) {
  setAccessToken(null);
  return render(
    <MemoryRouter initialEntries={[{ pathname: route, state }]}>
      <AuthProvider>
        <Routes><Route path={path} element={ui} /><Route path="*" element={<Probe />} /></Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}
// refresh endpoint answer used by AuthProvider on mount
export const anonymousRefresh = err(401, "invalid_refresh", "Not signed in.");
