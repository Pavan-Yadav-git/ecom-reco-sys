# ecom-reco-sys

Full-stack e-commerce recommendation app built with FastAPI, Next.js, PostgreSQL (`pgvector`), and Redis. No LLMs and no custom model training — recommendations use deterministic ranking algorithms plus pretrained 384-d embeddings (`sentence-transformers/all-MiniLM-L6-v2`) with a lightweight hashing fallback for low-memory environments.

## Features

- **Storefront (Next.js 14, TypeScript, Tailwind):**
  - Home feed with personalized picks, trending, best-sellers, recently viewed, featured categories, and brands.
  - Paginated catalog with category, brand, price, rating, stock filters, and sorting.
  - Product detail pages showing similar items, frequently bought together (with lift score), and customers also viewed.
  - Hybrid search (`keyword`, `semantic`, `hybrid`) with suggestions and filter controls.
  - Auth (Argon2 + JWT access/refresh), wishlist, persistent cart, demo checkout, order history, and category preferences.
- **Admin dashboard (`/admin`, role-protected):**
  - Store KPIs and charts (daily demo revenue, most viewed categories).
  - Recommendation impressions, attributed clicks, CTR, conversion rate, and per-strategy latency.
  - Embedding model status, cache hit rate, product create/deactivate, live weight tuning, embedding sync, and offline evaluation trigger.
- **Backend (`backend/`):**
  - 21 normalized SQLAlchemy tables managed with Alembic (`0001_initial_schema`).
  - Fail-open Redis cache with user/session-scoped keys.
  - Idempotent event tracking where recommendation clicks are only counted if tied to a real impression.
  - Optional future adapter stubs in `backend/app/recommendation/adapters/` (Implicit ALS, LightFM, XGBoost).
  - JSON logs, request IDs, rate limiting, and `/api/v1/metrics` for Prometheus.

## Architecture

```mermaid
flowchart LR
    UI["Next.js (Vercel)"] --> API["FastAPI (Render)"]
    API --> Reco["Recommendation Engine"]
    API --> Search["Hybrid Search"]
    Reco --> Emb["Embeddings (MiniLM / fallback)"]
    Search --> Emb
    API --> DB["PostgreSQL + pgvector (Supabase)"]
    API --> Cache["Redis (Upstash, fail-open)"]
```

## Layout

```text
├── frontend/          # Next.js App Router storefront & admin UI
├── backend/           # FastAPI app, recommendation engine, Alembic, tests
├── data/              # Dataset notes and CSV import schema
├── ml/evaluation/     # Offline evaluation JSON output
├── infrastructure/    # Postgres init, Prometheus, Grafana, Nginx
├── docs/              # Architecture, schema, API, deployment, security
├── render.yaml        # Render blueprint for backend
└── docker-compose.yml # Local full-stack setup
```

## Running locally

### Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

Optional profiles:
```bash
docker compose --profile monitoring up --build   # Prometheus (9090) + Grafana (3001)
docker compose --profile mlops up --build        # MLflow (5000)
```

### Backend only (SQLite)

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python scripts/seed_data.py
python scripts/run_evaluation.py
uvicorn app.main:app --reload --port 8000
```

Seeded demo accounts (override via env):
- Shopper: `demo@ecomrecosys.com` / `DemoShopper!2026`
- Admin: `admin@ecomrecosys.com` / `AdminDemo!2026`

## Cloud deployment (Vercel + Render + Supabase + Upstash)

See [docs/deployment.md](docs/deployment.md) for the step-by-step setup covering Supabase (`pgvector`), Upstash Redis, Render (`render.yaml`), and Vercel (`frontend/`).

## Offline evaluation

Run against the deterministic seed dataset (`120` products, `17` users, chronological `75/25` split, `K=10`, saved to `ml/evaluation/latest_evaluation.json`). The local run below used the deterministic hash fallback because `sentence-transformers` weights were disabled offline.

| Strategy | Precision@10 | Recall@10 | NDCG@10 | MAP@10 | Coverage | Diversity | Novelty |
|---|---:|---:|---:|---:|---:|---:|---:|
| `popularity` | 0.0412 | 0.0703 | 0.0449 | 0.0192 | 0.1667 | 0.4706 | 5.2855 |
| `content_based` (fallback) | 0.0235 | 0.0310 | 0.0259 | 0.0084 | 0.6083 | 0.3824 | 7.8712 |
| `hybrid` | 0.0353 | 0.0588 | 0.0422 | 0.0177 | 0.1667 | 0.4588 | 5.3070 |

## Tests

```bash
# Backend
cd backend && pytest

# Frontend (Node 20+)
cd frontend && npm install && npm test

# E2E
cd frontend && npx playwright test
```

## Notes

- No real payment processing or LLM assistant is included.
- Full docs live in [docs/](docs/). Dataset attribution is in [data/README.md](data/README.md).
