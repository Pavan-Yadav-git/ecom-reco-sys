"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api } from "@/services/api";
import {
  clearStoredTokens,
  getStoredToken,
  setStoredTokens,
} from "@/lib/utils";
import type { User } from "@/types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  isAdmin: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (email: string, fullName: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  toast: (msg: string, tone?: "info" | "error" | "success") => void;
  cartCount: number;
  refreshCartCount: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside Providers");
  return ctx;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 15_000, retry: 1, refetchOnWindowFocus: false },
        },
      })
  );
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [cartCount, setCartCount] = useState(0);
  const [toastMsg, setToastMsg] = useState<{
    text: string;
    tone: "info" | "error" | "success";
  } | null>(null);

  const toast = (text: string, tone: "info" | "error" | "success" = "info") => {
    setToastMsg({ text, tone });
    window.setTimeout(() => setToastMsg(null), 3200);
  };

  const refreshCartCount = async () => {
    if (!getStoredToken("access")) {
      setCartCount(0);
      return;
    }
    try {
      const c = await api.getCart();
      setCartCount(c.item_count);
    } catch {
      setCartCount(0);
    }
  };

  const refreshUser = async () => {
    if (!getStoredToken("access")) {
      setUser(null);
      setCartCount(0);
      setLoading(false);
      return;
    }
    try {
      const me = await api.me();
      setUser(me);
      await refreshCartCount();
    } catch {
      setUser(null);
      setCartCount(0);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void refreshUser();
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.login({ email, password });
    setStoredTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    await refreshCartCount();
    queryClient.invalidateQueries();
    return res.user;
  };

  const register = async (email: string, fullName: string, password: string) => {
    const res = await api.register({ email, full_name: fullName, password });
    setStoredTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    setCartCount(0);
    queryClient.invalidateQueries();
    return res.user;
  };

  const logout = async () => {
    await api.logout().catch(() => null);
    clearStoredTokens();
    setUser(null);
    setCartCount(0);
    queryClient.invalidateQueries();
    toast("Signed out", "info");
  };

  return (
    <QueryClientProvider client={queryClient}>
      <AuthContext.Provider
        value={{
          user,
          loading,
          isAdmin: user?.role?.toLowerCase() === "admin",
          login,
          register,
          logout,
          refreshUser,
          toast,
          cartCount,
          refreshCartCount,
        }}
      >
        {children}
        {toastMsg && (
          <div className="fixed bottom-5 right-5 z-50">
            <div
              className={
                toastMsg.tone === "error"
                  ? "rounded-lg border border-rose-200 bg-rose-600 px-4 py-2.5 text-sm font-medium text-white shadow-lg"
                  : toastMsg.tone === "success"
                  ? "rounded-lg border border-emerald-200 bg-emerald-600 px-4 py-2.5 text-sm font-medium text-white shadow-lg"
                  : "rounded-lg border border-slate-700 bg-slate-900 px-4 py-2.5 text-sm font-medium text-white shadow-lg"
              }
            >
              {toastMsg.text}
            </div>
          </div>
        )}
      </AuthContext.Provider>
    </QueryClientProvider>
  );
}
