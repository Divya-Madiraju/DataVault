import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { apiFetch, tokenStore, UNAUTHORIZED_EVENT } from "@/services/api";
import type { MeResponse, TokenPairResponse } from "@/types/api";

interface AuthContextValue {
  me: MeResponse | null;
  loading: boolean;
  hasPermission: (code: string) => boolean;
  refreshMe: () => Promise<void>;
  completeAuth: (pair: TokenPairResponse) => Promise<void>;
  logout: () => Promise<void>;
  switchOrg: (orgId: string) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshMe = useCallback(async () => {
    if (!tokenStore.getAccess()) {
      setMe(null);
      setLoading(false);
      return;
    }
    try {
      const data = await apiFetch<MeResponse>("/auth/me");
      setMe(data);
      if (data.organization?.id) {
        tokenStore.setOrgId(data.organization.id);
      }
    } catch {
      tokenStore.clear();
      setMe(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshMe();
  }, [refreshMe]);

  useEffect(() => {
    const onUnauthorized = () => {
      tokenStore.clear();
      setMe(null);
      setLoading(false);
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, []);

  const completeAuth = useCallback(
    async (pair: TokenPairResponse) => {
      if (pair.access_token && pair.refresh_token) {
        tokenStore.setSession(pair.access_token, pair.refresh_token, pair.organization_id);
        await refreshMe();
      }
    },
    [refreshMe],
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch("/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: tokenStore.getRefresh() }),
      });
    } catch {
      // always clear client state
    }
    tokenStore.clear();
    setMe(null);
  }, []);

  const switchOrg = useCallback(
    async (orgId: string) => {
      tokenStore.setOrgId(orgId);
      await refreshMe();
    },
    [refreshMe],
  );

  const hasPermission = useCallback(
    (code: string) => Boolean(me?.user.is_superadmin || me?.permissions.includes(code)),
    [me],
  );

  return (
    <AuthContext.Provider
      value={{ me, loading, hasPermission, refreshMe, completeAuth, logout, switchOrg }}
    >
      {children}
    </AuthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
