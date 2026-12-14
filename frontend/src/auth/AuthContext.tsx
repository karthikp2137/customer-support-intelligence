import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { configureClient } from "../api/client";
import { api } from "../api/endpoints";
import type { UserOut } from "../api/types";
import { isTokenUsable, tokenExpiry, tokenStore } from "./token";

type Status = "loading" | "authenticated" | "anonymous";

interface AuthValue {
  status: Status;
  user: UserOut | null;
  login: (email: string, password: string) => Promise<UserOut>;
  logout: () => void;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserOut | null>(null);
  const [status, setStatus] = useState<Status>("loading");
  const tokenRef = useRef<string | null>(null);
  const expiryTimer = useRef<number | undefined>(undefined);

  const logout = useCallback(() => {
    tokenRef.current = null;
    tokenStore.clear();
    window.clearTimeout(expiryTimer.current);
    setUser(null);
    setStatus("anonymous");
  }, []);

  const adoptToken = useCallback(
    (token: string) => {
      tokenRef.current = token;
      tokenStore.set(token);
      const exp = tokenExpiry(token);
      window.clearTimeout(expiryTimer.current);
      // Log out when the JWT expires rather than letting the next request fail.
      if (exp) expiryTimer.current = window.setTimeout(logout, Math.max(0, exp - Date.now()));
    },
    [logout],
  );

  useEffect(() => {
    configureClient({ getToken: () => tokenRef.current, onUnauthorized: logout });
    const saved = tokenStore.get();
    if (!isTokenUsable(saved)) {
      logout();
      return;
    }
    adoptToken(saved);
    // The server is the authority on whether the session is still valid and on the user's role.
    api
      .me()
      .then((me) => {
        setUser(me);
        setStatus("authenticated");
      })
      .catch(logout);
    return () => window.clearTimeout(expiryTimer.current);
  }, [adoptToken, logout]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await api.login(email, password);
      adoptToken(res.access_token);
      setUser(res.user);
      setStatus("authenticated");
      return res.user;
    },
    [adoptToken],
  );

  const value = useMemo(() => ({ status, user, login, logout }), [status, user, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
