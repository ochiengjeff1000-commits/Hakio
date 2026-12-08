import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { api, refreshSession, setAccessToken, setSessionLostHandler } from "../services/api";
import type { AuthPayload, Me } from "../types";

type State = "loading" | "authenticated" | "anonymous";
interface Ctx {
  user: Me | null; state: State;
  signIn: (p: AuthPayload) => void; signOut: () => Promise<void>; reload: () => Promise<void>; setUser: (u: Me) => void;
}
const AuthContext = createContext<Ctx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null>(null);
  const [state, setState] = useState<State>("loading");

  useEffect(() => {
    let alive = true;
    setSessionLostHandler(() => { setAccessToken(null); setUser(null); setState("anonymous"); });
    // Restore the session after a page reload using the HttpOnly refresh cookie (access token lives in memory only).
    refreshSession().then((data) => {
      if (!alive) return;
      if (data) { setUser(data.user); setState("authenticated"); } else setState("anonymous");
    });
    return () => { alive = false; setSessionLostHandler(null); };
  }, []);

  const signIn = useCallback((p: AuthPayload) => { setAccessToken(p.access); setUser(p.user); setState("authenticated"); }, []);
  const signOut = useCallback(async () => {
    try { await api.post("/auth/logout/", {}, false); } catch { /* cookie is cleared server-side; local state is cleared regardless */ }
    setAccessToken(null); setUser(null); setState("anonymous");
  }, []);
  const reload = useCallback(async () => { setUser(await api.get<Me>("/account/me/")); }, []);

  const value = useMemo(() => ({ user, state, signIn, signOut, reload, setUser }), [user, state, signIn, signOut, reload]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const c = useContext(AuthContext);
  if (!c) throw new Error("useAuth must be used inside AuthProvider");
  return c;
}
