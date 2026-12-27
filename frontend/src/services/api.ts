import {
  clearStoredTokens,
  getOrCreateSessionId,
  getStoredToken,
} from "@/lib/utils";
import type {
  Brand,
  Cart,
  Category,
  HomeRecommendations,
  Order,
  PaginatedResponse,
  ProductDetail,
  ProductSummary,
  RecommendationConfig,
  RecommendationResponse,
  SearchResponse,
  TokenResponse,
  User,
  UserPreferences,
  WishlistItem,
} from "@/types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(message: string, status: number, code = "API_ERROR") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  const token = getStoredToken("access");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (typeof window !== "undefined") {
    headers.set("X-Session-ID", getOrCreateSessionId());
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    let code = "HTTP_ERROR";
    try {
      const body = await res.json();
      if (body?.error?.message) {
        msg = body.error.message;
        code = body.error.code || code;
      }
    } catch {
      // ignore non-JSON error bodies
    }
    if (res.status === 401 && path === "/auth/me") {
      clearStoredTokens();
    }
    throw new ApiError(msg, res.status, code);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Auth
  register: (payload: { email: string; full_name: string; password: string }) =>
    request<TokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    request<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  logout: () => request<{ status: string }>("/auth/logout", { method: "POST" }),
  me: () => request<User>("/auth/me"),

  // User profile & preferences
  updateProfile: (full_name: string) =>
    request<User>("/users/me", {
      method: "PATCH",
      body: JSON.stringify({ full_name }),
    }),
  getPreferences: () => request<UserPreferences>("/users/me/preferences"),
  updatePreferences: (payload: Partial<UserPreferences>) =>
    request<UserPreferences>("/users/me/preferences", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getRecentlyViewed: (limit = 8) =>
    request<ProductSummary[]>(`/users/me/recently-viewed?limit=${limit}`),

  // Catalog
  getCategories: () => request<Category[]>("/categories"),
  getBrands: (featuredOnly = false) =>
    request<Brand[]>(`/brands?featured_only=${featuredOnly}`),
  getProducts: (params: Record<string, string | number | boolean | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== false) sp.set(k, String(v));
    });
    return request<PaginatedResponse<ProductSummary>>(`/products?${sp.toString()}`);
  },
  getProduct: (ref: string | number) => request<ProductDetail>(`/products/${ref}`),

  // Search
  search: (params: Record<string, string | number | boolean | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") sp.set(k, String(v));
    });
    return request<SearchResponse>(`/search?${sp.toString()}`);
  },

  // Recommendations
  getHomeRecommendations: (limit = 8) =>
    request<HomeRecommendations>(`/recommendations/home?limit=${limit}`),
  getSimilarProducts: (productId: number, limit = 8) =>
    request<RecommendationResponse>(
      `/recommendations/products/${productId}/similar?limit=${limit}`
    ),
  getFrequentlyBoughtTogether: (productId: number, limit = 4) =>
    request<RecommendationResponse>(
      `/recommendations/products/${productId}/frequently-bought-together?limit=${limit}`
    ),
  getAlsoViewed: (productId: number, limit = 4) =>
    request<RecommendationResponse>(
      `/recommendations/products/${productId}/also-viewed?limit=${limit}`
    ),

  // Events
  trackEvent: (payload: {
    event_type: string;
    product_id?: number;
    recommendation_request_id?: string;
    metadata?: Record<string, unknown>;
  }) =>
    request("/events", {
      method: "POST",
      body: JSON.stringify(payload),
    }).catch(() => null),

  // Commerce
  getCart: () => request<Cart>("/cart"),
  addToCart: (product_id: number, quantity = 1) =>
    request<Cart>("/cart/items", {
      method: "POST",
      body: JSON.stringify({ product_id, quantity }),
    }),
  updateCartItem: (product_id: number, quantity: number) =>
    request<Cart>(`/cart/items/${product_id}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    }),
  removeCartItem: (product_id: number) =>
    request<Cart>(`/cart/items/${product_id}`, { method: "DELETE" }),
  getWishlist: () => request<WishlistItem[]>("/wishlist"),
  addToWishlist: (product_id: number) =>
    request(`/wishlist/${product_id}`, { method: "POST" }),
  removeFromWishlist: (product_id: number) =>
    request(`/wishlist/${product_id}`, { method: "DELETE" }),
  checkout: (shipping_address: string) =>
    request<Order>("/orders/checkout", {
      method: "POST",
      body: JSON.stringify({ shipping_address }),
    }),
  getOrders: () => request<Order[]>("/orders"),

  // Admin & Analytics
  getOverviewAnalytics: () => request<Record<string, unknown>>("/analytics/overview"),
  getRecoAnalytics: () => request<Record<string, unknown>>("/analytics/recommendations"),
  getUserAnalytics: () => request<Record<string, unknown>>("/analytics/users"),
  getModelMonitoring: () => request<Record<string, unknown>>("/analytics/models"),
  getRecoConfig: () => request<RecommendationConfig>("/admin/config"),
  updateRecoConfig: (payload: Partial<RecommendationConfig>) =>
    request<RecommendationConfig>("/admin/config", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  createProduct: (payload: Record<string, unknown>) =>
    request<ProductSummary>("/admin/products", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateProduct: (id: number, payload: Record<string, unknown>) =>
    request<ProductSummary>(`/admin/products/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteProduct: (id: number) =>
    request(`/admin/products/${id}`, { method: "DELETE" }),
  syncEmbeddings: (force = false) =>
    request<Record<string, unknown>>(`/admin/embeddings/sync?force=${force}`, {
      method: "POST",
    }),
  runEvaluation: (k = 10) =>
    request<Record<string, unknown>>(`/admin/evaluation/run?k=${k}`, {
      method: "POST",
    }),
};
