import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatPrice(amount: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
  }).format(amount);
}

export function getOrCreateSessionId(): string {
  if (typeof window === "undefined") return "ssr";
  const key = "ecom_reco_session_id";
  let existing = window.localStorage.getItem(key);
  if (!existing) {
    existing = `sess-${crypto.randomUUID()}`;
    window.localStorage.setItem(key, existing);
  }
  return existing;
}

export function getStoredToken(key: "access" | "refresh"): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(
    key === "access" ? "ecom_reco_access_token" : "ecom_reco_refresh_token"
  );
}

export function setStoredTokens(access: string, refresh: string) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem("ecom_reco_access_token", access);
  window.localStorage.setItem("ecom_reco_refresh_token", refresh);
}

export function clearStoredTokens() {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem("ecom_reco_access_token");
  window.localStorage.removeItem("ecom_reco_refresh_token");
}
