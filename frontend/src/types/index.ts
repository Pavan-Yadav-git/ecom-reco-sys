export interface User {
  id: number;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface UserPreferences {
  preferred_categories: string[];
  preferred_brands: string[];
  price_sensitivity: "low" | "medium" | "high";
  email_opt_in: boolean;
}

export interface Category {
  id: number;
  name: string;
  slug: string;
  description?: string | null;
  parent_id?: number | null;
  is_active: boolean;
  product_count: number;
}

export interface Brand {
  id: number;
  name: string;
  slug: string;
  description?: string | null;
  is_featured: boolean;
  product_count: number;
}

export interface ProductImage {
  id: number;
  image_url: string;
  alt_text?: string | null;
  is_primary: boolean;
  sort_order: number;
}

export interface ProductSummary {
  id: number;
  sku: string;
  slug: string;
  title: string;
  price: number;
  discount_percent: number;
  final_price: number;
  rating: number;
  review_count: number;
  stock_quantity: number;
  in_stock: boolean;
  category_id: number;
  category_name: string;
  category_slug: string;
  brand_id: number;
  brand_name: string;
  primary_image?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface ProductDetail extends ProductSummary {
  description: string;
  attributes: Record<string, string | number | boolean>;
  tags: string[];
  images: ProductImage[];
  has_embedding: boolean;
  embedding_model?: string | null;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface RecommendedItem {
  product: ProductSummary;
  score: number;
  rank: number;
  strategy: string;
  explanation: string;
  score_breakdown: Record<string, number>;
  association_metrics?: {
    co_occurrence_count: number;
    support: number;
    confidence: number;
    lift: number;
  } | null;
}

export interface RecommendationResponse {
  recommendation_id: string;
  context: string;
  strategy: string;
  user_id?: number | null;
  source_product_id?: number | null;
  is_cold_start: boolean;
  cache_hit: boolean;
  latency_ms: number;
  model_info: {
    active_model?: string;
    is_fallback?: boolean;
    dimension?: number;
  };
  items: RecommendedItem[];
}

export interface HomeRecommendations {
  recommended_for_you: RecommendationResponse;
  trending: RecommendationResponse;
  best_selling: RecommendationResponse;
  recently_viewed: ProductSummary[];
  featured_categories: Category[];
  featured_brands: Brand[];
}

export interface SearchResultItem {
  product: ProductSummary;
  relevance_score: number;
  keyword_score: number;
  semantic_score: number;
  match_reason: string;
}

export interface SearchResponse {
  query: string;
  mode: "keyword" | "semantic" | "hybrid";
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  latency_ms: number;
  embedding_is_fallback: boolean;
  items: SearchResultItem[];
  suggestions: string[];
}

export interface CartItem {
  id: number;
  product_id: number;
  quantity: number;
  unit_price: number;
  discount_percent: number;
  final_unit_price: number;
  line_total: number;
  product: ProductSummary;
}

export interface Cart {
  items: CartItem[];
  item_count: number;
  subtotal: number;
  discount_total: number;
  total_amount: number;
}

export interface WishlistItem {
  id: number;
  product_id: number;
  added_at: string;
  product: ProductSummary;
}

export interface OrderItem {
  id: number;
  product_id: number;
  product_title: string;
  product_slug: string;
  primary_image?: string | null;
  quantity: number;
  unit_price: number;
  discount_percent: number;
  line_total: number;
}

export interface Order {
  id: number;
  order_number: string;
  user_id: number;
  subtotal: number;
  discount_total: number;
  total_amount: number;
  status: string;
  is_demo: boolean;
  shipping_address?: string | null;
  created_at: string;
  items: OrderItem[];
}

export interface RecommendationConfig {
  content_weight: number;
  popularity_weight: number;
  cooccurrence_weight: number;
  recency_weight: number;
  default_limit: number;
  similarity_threshold: number;
  category_diversity: number;
  cache_ttl_seconds: number;
  keyword_search_weight: number;
  semantic_search_weight: number;
  min_support_count: number;
  updated_at: string;
}
