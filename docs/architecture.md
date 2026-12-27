# ecom-reco-sys Architecture

## Overview

`ecom-reco-sys` is an intelligent, non-LLM e-commerce recommendation platform combining pretrained text embeddings (`sentence-transformers/all-MiniLM-L6-v2`, 384-dim) stored in PostgreSQL with `pgvector` and deterministic recommendation algorithms (popularity with time decay, content similarity, item-to-item co-occurrence, frequently bought together via association rules, and a configurable rule-based hybrid ranker).

**Design constraint:** No LLM is included anywhere in the runtime or startup path. No custom model training or fine-tuning is performed for the MVP.

```mermaid
flowchart TB
    subgraph Client["Customer & Admin Browser"]
        NextJS["Next.js App Router Frontend<br/>(TypeScript, Tailwind, TanStack Query, Recharts)"]
    end

    subgraph Edge["Ingress / Reverse Proxy"]
        Nginx["Nginx (Production)"]
    end

    subgraph Backend["FastAPI Backend (ecom-reco-sys)"]
        API["REST API v1<br/>Auth / Catalog / Search / Cart / Orders / Reco / Admin"]
        RecoEngine["Recommendation Engine<br/>Popularity · Content · Item-Sim · FBT · Hybrid · Explanations"]
        SearchEngine["Hybrid Search Engine<br/>Keyword (FTS/ILIKE) + Vector Similarity"]
        EmbedService["Embedding Service (Lazy)<br/>all-MiniLM-L6-v2 (384-d) + Deterministic Fallback"]
        EventSvc["Event & Attribution Tracker"]
        Metrics["Prometheus Metrics & Structured JSON Logger"]
    end

    subgraph Storage["Data & Cache Layer"]
        PG["PostgreSQL 16 + pgvector<br/>21 Normalized Tables + Vector Index"]
        Redis["Redis 7<br/>TTL Cache + Graceful Fallback"]
    end

    subgraph MLOps["Optional Profiles"]
        MLflow["MLflow Tracking Server"]
        Prom["Prometheus"]
        Grafana["Grafana Dashboards"]
    end

    NextJS --> Nginx --> API
    NextJS -.->|"dev"| API
    API --> RecoEngine
    API --> SearchEngine
    API --> EventSvc
    API --> Metrics
    RecoEngine --> EmbedService
    SearchEngine --> EmbedService
    API --> PG
    API --> Redis
    RecoEngine --> Redis
    RecoEngine --> PG
    EventSvc --> PG
    Metrics --> Prom --> Grafana
    Backend -.->|"optional"| MLflow
```

## Key Architectural Decisions

1. **No LLM, No Unmeasured Claims:** Strictly deterministic ranking and pretrained `all-MiniLM-L6-v2` embeddings only. If `sentence-transformers` or Hugging Face downloads are unavailable, a deterministic 384-dim hashed TF-IDF fallback keeps semantic search and content recommendations functional while explicitly flagging `is_fallback: true` in `/health`, `/admin/models`, and API metadata.
2. **PostgreSQL + pgvector First, SQLite Testable:** All 21 normalized tables use SQLAlchemy 2.x with cross-dialect compatible types (`VectorType` uses native `pgvector.sqlalchemy.Vector(384)` on PostgreSQL and JSON float arrays on SQLite so local pytest runs execute the full stack with zero external dependencies).
3. **Fail-Open Redis Caching:** Every user-specific cache key includes `user_id` or `session_id` to prevent cross-user leakage. If Redis is down, `CacheService` transparently falls back to direct database queries and tracks cache-bypass metrics.
4. **Traceable Attribution:** Every recommendation response generates a `recommendation_request_id` stored alongside `recommendation_impressions`. Clicks are only credited as `recommendation_clicks` when tied to a genuine impression for the same request and product.
5. **Future Extension Adapters:** Clean abstract interfaces (`BaseRecommender`, plus adapter stubs under `backend/app/recommendation/adapters/`) isolate future Implicit ALS, LightFM, and XGBoost learning-to-rank integrations without imposing MVP dependencies.
