import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { api, getStoredToken, setStoredToken } from "@/services/api";
import type { UserProfile, UserRole } from "@/types/api";

const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL?.trim() || "";
const SUPABASE_ANON_KEY = import.meta.env.VITE_SUPABASE_ANON_KEY?.trim() || "";

export const supabaseClient: SupabaseClient | null =
  SUPABASE_URL && SUPABASE_ANON_KEY
    ? createClient(SUPABASE_URL, SUPABASE_ANON_KEY)
    : null;

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  isAuthenticated: boolean;
  supabaseEnabled: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (fullName: string, email: string, password: string, organization?: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  hasRole: (...roles: UserRole[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const refreshProfile = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const { data } = await api.get<UserProfile>("/api/v1/auth/me");
      setUser(data);
    } catch {
      setStoredToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshProfile();
  }, [refreshProfile]);

  const login = async (email: string, password: string) => {
    if (supabaseClient) {
      const { data, error } = await supabaseClient.auth.signInWithPassword({ email, password });
      if (error || !data.session?.access_token) {
        throw new Error(error?.message || "Supabase sign-in failed.");
      }
      setStoredToken(data.session.access_token);
      await refreshProfile();
      return;
    }

    const { data } = await api.post<{ access_token: string; user: UserProfile }>("/api/v1/auth/login", {
      email,
      password,
    });
    setStoredToken(data.access_token);
    setUser(data.user);
  };

  const register = async (fullName: string, email: string, password: string, organization?: string) => {
    if (supabaseClient) {
      const { error } = await supabaseClient.auth.signUp({
        email,
        password,
        options: { data: { full_name: fullName, organization } },
      });
      if (error) throw new Error(error.message);
      return;
    }

    const { data } = await api.post<{ access_token: string; user: UserProfile }>("/api/v1/auth/register", {
      full_name: fullName,
      email,
      password,
      organization: organization || null,
    });
    setStoredToken(data.access_token);
    setUser(data.user);
  };

  const logout = async () => {
    try {
      if (getStoredToken()) {
        await api.post("/api/v1/auth/logout");
      }
      if (supabaseClient) {
        await supabaseClient.auth.signOut();
      }
    } catch {
      // ignore logout error
    } finally {
      setStoredToken(null);
      setUser(null);
    }
  };

  const hasRole = (...roles: UserRole[]) => (user ? roles.includes(user.role) : false);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isAuthenticated: Boolean(user),
        supabaseEnabled: Boolean(supabaseClient),
        login,
        register,
        logout,
        refreshProfile,
        hasRole,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
