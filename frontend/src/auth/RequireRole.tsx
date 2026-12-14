import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Spinner } from "../components/ui";
import { useAuth } from "./AuthContext";
import { homeFor, isStaffRole } from "./token";

/** Client-side route guard. It only decides what to render: every API call is still
 *  authorized by the server, which also redacts model output for customers. */
export function RequireRole({ area, children }: { area: "customer" | "staff"; children: ReactNode }) {
  const { status, user } = useAuth();
  const location = useLocation();

  if (status === "loading") return <Spinner label="Checking your session" />;
  if (status === "anonymous" || !user) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  const allowed = area === "staff" ? isStaffRole(user.role) : user.role === "customer";
  return allowed ? <>{children}</> : <Navigate to={homeFor(user.role)} replace />;
}

export function RedirectHome() {
  const { status, user } = useAuth();
  if (status === "loading") return <Spinner label="Loading" />;
  return <Navigate to={user ? homeFor(user.role) : "/login"} replace />;
}
