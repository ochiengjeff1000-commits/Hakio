import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { FullPageSpinner } from "./ui";

export function RequireAuth() {
  const { state } = useAuth();
  const loc = useLocation();
  if (state === "loading") return <FullPageSpinner />;
  if (state === "anonymous") return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <Outlet />;
}

export function RedirectIfAuthed() {
  const { state } = useAuth();
  if (state === "loading") return <FullPageSpinner />;
  if (state === "authenticated") return <Navigate to="/app" replace />;
  return <Outlet />;
}
