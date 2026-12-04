import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api, setCsrfToken, setTenantId, setUnauthorizedHandler } from '../api/client';
import type { Me, Role, Tenant } from '../api/types';

const TENANT_KEY = 'apprepo.tenant';

interface AuthState {
  me: Me | null;
  loading: boolean;
  tenantId: string | null;
  tenantName: string | null;
  role: Role | null;
  tenants: { id: string; name: string; code: string }[];
  login: (email: string, password: string) => Promise<Me>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
  selectTenant: (id: string) => void;
  /** Berechtigungen im aktiven Mandanten (Backend prüft unabhängig davon serverseitig). */
  can: { write: boolean; delete: boolean; manageUsers: boolean; manageTenant: boolean; readAll: boolean };
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [tenantId, setTenant] = useState<string | null>(null);
  const [allTenants, setAllTenants] = useState<Tenant[]>([]);

  const applyMe = useCallback(async (data: Me | null) => {
    setMe(data);
    setCsrfToken(data?.csrf_token ?? null);
    if (!data) {
      setTenant(null);
      setTenantId(null);
      return;
    }
    let choices = data.memberships.map((m) => m.tenant_id);
    if (data.is_platform_admin && !data.must_change_password) {
      const ts = await api.get<Tenant[]>('/tenants');
      setAllTenants(ts);
      choices = ts.map((t) => t.id);
    }
    const stored = localStorage.getItem(TENANT_KEY);
    const pick = stored && choices.includes(stored) ? stored : (choices[0] ?? null);
    setTenantId(pick);
    setTenant(pick);
  }, []);

  const reload = useCallback(async () => {
    try {
      await applyMe(await api.get<Me>('/auth/me'));
    } catch {
      await applyMe(null);
    }
  }, [applyMe]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setMe(null);
      setCsrfToken(null);
    });
    reload().finally(() => setLoading(false));
  }, [reload]);

  const login = useCallback(
    async (email: string, password: string) => {
      const data = await api.post<Me>('/auth/login', { email, password });
      qc.clear();
      await applyMe(data);
      return data;
    },
    [applyMe, qc],
  );

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout');
    } finally {
      qc.clear();
      await applyMe(null);
    }
  }, [applyMe, qc]);

  const selectTenant = useCallback(
    (id: string) => {
      localStorage.setItem(TENANT_KEY, id);
      setTenantId(id);
      setTenant(id);
      qc.clear();
    },
    [qc],
  );

  const value = useMemo<AuthState>(() => {
    const membership = me?.memberships.find((m) => m.tenant_id === tenantId);
    const role: Role | null = me?.is_platform_admin ? 'tenant_admin' : (membership?.role ?? null);
    const tenants = me?.is_platform_admin
      ? allTenants.map((t) => ({ id: t.id, name: t.name, code: t.customer_code }))
      : (me?.memberships ?? []).map((m) => ({ id: m.tenant_id, name: m.tenant_name, code: m.customer_code }));
    const isAdmin = role === 'tenant_admin';
    const isWriter = isAdmin || role === 'app_manager';
    return {
      me,
      loading,
      tenantId,
      tenantName: tenants.find((t) => t.id === tenantId)?.name ?? null,
      role,
      tenants,
      login,
      logout,
      reload,
      selectTenant,
      can: { write: isWriter, delete: isAdmin, manageUsers: isAdmin, manageTenant: isAdmin, readAll: isWriter },
    };
  }, [me, loading, tenantId, allTenants, login, logout, reload, selectTenant]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth außerhalb von AuthProvider');
  return ctx;
}
