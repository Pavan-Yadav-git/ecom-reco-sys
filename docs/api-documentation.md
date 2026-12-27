# API Documentation (`ecom-reco-sys`)

Interactive OpenAPI documentation is available at `/docs` (Swagger UI) and `/redoc` when the FastAPI backend is running.

Base prefix: `/api/v1`

## Health & Monitoring
- `GET /health/live` — Liveness probe
- `GET /health/ready` / `GET /health` — Readiness probe (DB, Redis, Embedding model, `llm_enabled: false`)
- `GET /metrics` — Prometheus metrics scrape endpoint

## Auth & Users
- `POST /auth/register` — Register customer account (returns JWT access + refresh tokens)
- `POST /auth/login` — Authenticate with email + password
- `POST /auth/refresh` — Exchange refresh token for new tokens
- `POST /auth/logout` — Stateless logout confirmation
- `GET /auth/me` — Current authenticated user
- `GET /users/me`, `PATCH /users/me` — View/update profile
- `GET /users/me/preferences`, `PUT /users/me/preferences` — Preferred categories/brands & price sensitivity
- `GET /users/me/recently-viewed` — User's recent `product_view` items

## Catalog & Search
- `GET /categories` — Active categories with product counts
- `GET /brands` — Brands (optional `?featured_only=true`)
- `GET /products` — Server-side paginated catalog with filters (`category`, `brand`, `q`, `min_price`, `max_price`, `min_rating`, `in_stock`, `on_sale`) and sorting (`popularity`, `price_asc`, `price_desc`, `rating`, `newest`)
- `GET /products/{id_or_slug}` — Product details, attributes, images, and embedding status
- `GET /search` — Keyword, semantic, or hybrid search (`q`, `mode`, filters, sorting, pagination, query suggestions)

## Commerce & Events
- `GET /cart`, `POST /cart/items`, `PATCH /cart/items/{product_id}`, `DELETE /cart/items/{product_id}`
- `GET /wishlist`, `POST /wishlist/{product_id}`, `DELETE /wishlist/{product_id}`
- `POST /orders/checkout` — Demo checkout creating an order + `purchase` events
- `GET /orders` — Authenticated user's order history
- `POST /events` — Idempotent interaction tracking with strict recommendation click attribution

## Recommendations
- `GET /recommendations/home` — Homepage sections (`recommended_for_you`, `trending`, `best_selling`, `recently_viewed`, `featured_categories`, `featured_brands`)
- `GET /recommendations/users/{user_id}` — Personalized hybrid recommendations (protected against cross-user reads)
- `GET /recommendations/products/{product_id}/similar` — Content-based cosine similarity
- `GET /recommendations/products/{product_id}/frequently-bought-together` — Association rules (support, confidence, lift) with fallback
- `GET /recommendations/products/{product_id}/also-viewed` — Item-to-item session co-occurrence with fallback
- `GET /recommendations/trending` — Time-decayed trending items
- `GET /recommendations/popular` — Weighted popularity items
- `GET /recommendations/explanations/{recommendation_id}` — Stored score breakdown & explanations for a served request

## Admin & Analytics (Admin Role Required)
- `GET /analytics/overview`, `/analytics/recommendations`, `/analytics/users`, `/analytics/models`
- `GET /admin/config`, `PATCH /admin/config` — Read/update live recommendation weights & cache TTL
- `POST /admin/categories` — Create category
- `POST /admin/products`, `PATCH /admin/products/{id}`, `DELETE /admin/products/{id}` (soft-deactivate)
- `POST /admin/embeddings/sync` — Batch sync embeddings (optional MLflow logging)
- `POST /admin/evaluation/run?k=10` — Execute chronological offline evaluation
