from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Generic, List, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int


# --- Auth & Users ---
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserOut"


class UserPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    preferred_categories: List[str] = Field(default_factory=list)
    preferred_brands: List[str] = Field(default_factory=list)
    price_sensitivity: str = "medium"
    email_opt_in: bool = True


class UserPreferenceUpdate(BaseModel):
    preferred_categories: Optional[List[str]] = None
    preferred_brands: Optional[List[str]] = None
    price_sensitivity: Optional[str] = Field(default=None, pattern="^(low|medium|high)$")
    email_opt_in: Optional[bool] = None


class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class UserProfileUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)


# --- Catalog ---
class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str
    description: Optional[str] = None
    parent_id: Optional[int] = None
    is_active: bool = True
    product_count: int = 0


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: Optional[str] = None
    description: Optional[str] = None
    parent_id: Optional[int] = None


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str
    description: Optional[str] = None
    is_featured: bool = False
    product_count: int = 0


class ProductImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    image_url: str
    alt_text: Optional[str] = None
    is_primary: bool = False
    sort_order: int = 0


class ProductSummaryOut(BaseModel):
    id: int
    sku: str
    slug: str
    title: str
    price: float
    discount_percent: float
    final_price: float
    rating: float
    review_count: int
    stock_quantity: int
    in_stock: bool
    category_id: int
    category_name: str
    category_slug: str
    brand_id: int
    brand_name: str
    primary_image: Optional[str] = None
    is_active: bool = True
    created_at: datetime


class ProductDetailOut(ProductSummaryOut):
    description: str
    attributes: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    images: List[ProductImageOut] = Field(default_factory=list)
    has_embedding: bool = False
    embedding_model: Optional[str] = None


class ProductCreate(BaseModel):
    sku: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=2, max_length=220)
    description: str = Field(min_length=5)
    price: float = Field(gt=0)
    discount_percent: float = Field(default=0.0, ge=0.0, le=90.0)
    stock_quantity: int = Field(default=0, ge=0)
    category_id: int
    brand_id: int
    attributes: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    image_url: Optional[str] = None
    is_active: bool = True


class ProductUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=220)
    description: Optional[str] = None
    price: Optional[float] = Field(default=None, gt=0)
    discount_percent: Optional[float] = Field(default=None, ge=0.0, le=90.0)
    stock_quantity: Optional[int] = Field(default=None, ge=0)
    category_id: Optional[int] = None
    brand_id: Optional[int] = None
    attributes: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    is_active: Optional[bool] = None


# --- Cart, Wishlist & Orders ---
class CartItemAdd(BaseModel):
    product_id: int
    quantity: int = Field(default=1, ge=1, le=50)


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=1, le=50)


class CartItemOut(BaseModel):
    id: int
    product_id: int
    quantity: int
    unit_price: float
    discount_percent: float
    final_unit_price: float
    line_total: float
    product: ProductSummaryOut


class CartOut(BaseModel):
    items: List[CartItemOut]
    item_count: int
    subtotal: float
    discount_total: float
    total_amount: float


class WishlistItemOut(BaseModel):
    id: int
    product_id: int
    added_at: datetime
    product: ProductSummaryOut


class CheckoutRequest(BaseModel):
    shipping_address: str = Field(default="123 Demo Street, Sample City", min_length=5, max_length=500)


class OrderItemOut(BaseModel):
    id: int
    product_id: int
    product_title: str
    product_slug: str
    primary_image: Optional[str] = None
    quantity: int
    unit_price: float
    discount_percent: float
    line_total: float


class OrderOut(BaseModel):
    id: int
    order_number: str
    user_id: int
    subtotal: float
    discount_total: float
    total_amount: float
    status: str
    is_demo: bool
    shipping_address: Optional[str] = None
    created_at: datetime
    items: List[OrderItemOut]


# --- Events ---
VALID_EVENT_TYPES = (
    "product_view",
    "product_click",
    "search",
    "add_to_cart",
    "remove_from_cart",
    "add_to_wishlist",
    "remove_from_wishlist",
    "purchase",
    "recommendation_impression",
    "recommendation_click",
)


class EventCreate(BaseModel):
    event_id: Optional[str] = Field(default=None, max_length=64)
    event_type: str
    product_id: Optional[int] = None
    session_id: Optional[str] = Field(default=None, max_length=120)
    recommendation_request_id: Optional[str] = Field(default=None, max_length=64)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EventOut(BaseModel):
    id: int
    event_id: str
    event_type: str
    attributed_click: bool = False
    deduplicated: bool = False


# --- Recommendations & Search ---
class RecommendedItemOut(BaseModel):
    product: ProductSummaryOut
    score: float
    rank: int
    strategy: str
    explanation: str
    score_breakdown: Dict[str, float] = Field(default_factory=dict)
    association_metrics: Optional[Dict[str, float]] = None


class RecommendationResponse(BaseModel):
    recommendation_id: str
    context: str
    strategy: str
    user_id: Optional[int] = None
    source_product_id: Optional[int] = None
    is_cold_start: bool = False
    cache_hit: bool = False
    latency_ms: float = 0.0
    model_info: Dict[str, Any] = Field(default_factory=dict)
    items: List[RecommendedItemOut]


class HomeRecommendationsOut(BaseModel):
    recommended_for_you: RecommendationResponse
    trending: RecommendationResponse
    best_selling: RecommendationResponse
    recently_viewed: List[ProductSummaryOut]
    featured_categories: List[CategoryOut]
    featured_brands: List[BrandOut]


class SearchResultItemOut(BaseModel):
    product: ProductSummaryOut
    relevance_score: float
    keyword_score: float
    semantic_score: float
    match_reason: str


class SearchResponseOut(BaseModel):
    query: str
    mode: str
    total: int
    page: int
    page_size: int
    total_pages: int
    latency_ms: float
    embedding_is_fallback: bool
    fallback_reason: Optional[str] = None
    items: List[SearchResultItemOut]
    suggestions: List[str] = Field(default_factory=list)


# --- Admin & Config ---
class RecommendationConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    content_weight: float
    popularity_weight: float
    cooccurrence_weight: float
    recency_weight: float
    default_limit: int
    similarity_threshold: float
    category_diversity: float
    cache_ttl_seconds: int
    keyword_search_weight: float
    semantic_search_weight: float
    min_support_count: int
    updated_at: datetime


class RecommendationConfigUpdate(BaseModel):
    content_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    popularity_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    cooccurrence_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    recency_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    default_limit: Optional[int] = Field(default=None, ge=1, le=50)
    similarity_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    category_diversity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    cache_ttl_seconds: Optional[int] = Field(default=None, ge=0, le=86400)
    keyword_search_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    semantic_search_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    min_support_count: Optional[int] = Field(default=None, ge=1, le=20)
