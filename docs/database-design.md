# Database Design (`ecom-reco-sys`)

All 21 normalized tables are defined via SQLAlchemy 2.x ORM in `backend/app/models/` and managed with Alembic migrations in `backend/migrations/`.

## Core Entity Groups

1. **Identity & RBAC:** `roles`, `users`, `user_preferences`
2. **Catalog & Vectors:** `categories`, `brands`, `products`, `product_images`, `product_embeddings`
3. **Behavior & Search Logs:** `user_events`, `search_logs`
4. **Commerce Flows:** `carts`, `cart_items`, `wishlists`, `wishlist_items`, `orders`, `order_items`
5. **Recommendation Observability:** `recommendation_requests`, `recommendation_impressions`, `recommendation_clicks`, `recommendation_config`, `model_registry`

## Relationships

```mermaid
erDiagram
    roles ||--o{ users : assigns
    users ||--o| user_preferences : has
    users ||--o| carts : owns
    users ||--o| wishlists : owns
    users ||--o{ orders : places
    users ||--o{ user_events : generates
    categories ||--o{ products : contains
    brands ||--o{ products : manufactures
    products ||--o{ product_images : has
    products ||--o| product_embeddings : encoded_as
    carts ||--o{ cart_items : holds
    products ||--o{ cart_items : referenced_by
    wishlists ||--o{ wishlist_items : holds
    orders ||--o{ order_items : contains
    products ||--o{ order_items : purchased_in
    recommendation_requests ||--o{ recommendation_impressions : serves
    recommendation_requests ||--o{ recommendation_clicks : attributes
```

## Vector Storage & Indexing

- On PostgreSQL 16 with `pgvector`, `product_embeddings.embedding` uses `vector(384)` with cosine similarity queries and an optional HNSW index (`CREATE INDEX ... USING hnsw (embedding vector_cosine_ops)`).
- On SQLite (local tests), embeddings serialize cleanly as JSON float arrays and cosine similarity is computed in vectorized NumPy.
- Embedding deduplication uses a SHA-256 `content_hash` computed from `title + description + category + brand + attributes` so unchanged products are never re-embedded.
- Every timestamp is stored in timezone-aware UTC (`DateTime(timezone=True)`).
