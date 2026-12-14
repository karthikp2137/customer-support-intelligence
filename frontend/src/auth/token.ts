import type { Role } from "../api/types";

const KEY = "csi.token";

/** Reads the `exp` claim (seconds) without verifying the signature; the server verifies. */
export function tokenExpiry(token: string): number | null {
  const part = token.split(".")[1];
  if (!part) return null;
  try {
    const json = atob(part.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(part.length / 4) * 4, "="));
    const exp = (JSON.parse(json) as { exp?: unknown }).exp;
    return typeof exp === "number" ? exp * 1000 : null;
  } catch {
    return null;
  }
}

export function isTokenUsable(token: string | null, now = Date.now(), skewMs = 30_000): token is string {
  if (!token) return false;
  const exp = tokenExpiry(token);
  return exp !== null && exp - skewMs > now;
}

// localStorage keeps the session across reloads. Trade-off: readable by any script on this origin
// (XSS); acceptable for this MVP with no third-party scripts. See README for the hardening note.
export const tokenStore = {
  get: (): string | null => localStorage.getItem(KEY),
  set: (t: string) => localStorage.setItem(KEY, t),
  clear: () => localStorage.removeItem(KEY),
};

export const isStaffRole = (role: Role) => role === "agent" || role === "admin";
export const homeFor = (role: Role) => (isStaffRole(role) ? "/agent/tickets" : "/portal/tickets");
