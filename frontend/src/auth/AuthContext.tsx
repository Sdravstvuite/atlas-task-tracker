import { createContext, useContext, useEffect, useState, ReactNode, useCallback } from "react";
import { ApiError, api, setToken } from "../api/client";
import type { User } from "../api/types";

interface AuthState {
  user: User | null;
  loading: boolean;
  backendDown: boolean;
  retry: () => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const Ctx = createContext<AuthState>(null as unknown as AuthState);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [backendDown, setBackendDown] = useState(false);

  const check = useCallback(() => {
    setLoading(true);
    api<User>("/auth/me")
      .then((u) => {
        setUser(u);
        setBackendDown(false);
      })
      .catch((err) => {
        // status 0 = сеть/backend недоступен (не путать с 401 «не авторизован»).
        setBackendDown(err instanceof ApiError && err.status === 0);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    check();
  }, [check]);

  async function login(email: string, password: string) {
    const r = await api<{ access_token: string }>("/auth/login", {
      method: "POST",
      body: { email, password },
    });
    setToken(r.access_token);
    setUser(await api<User>("/auth/me"));
    setBackendDown(false);
  }

  function logout() {
    setToken(null);
    setUser(null);
  }

  return (
    <Ctx.Provider value={{ user, loading, backendDown, retry: check, login, logout }}>
      {children}
    </Ctx.Provider>
  );
}

export function useAuth() {
  return useContext(Ctx);
}
