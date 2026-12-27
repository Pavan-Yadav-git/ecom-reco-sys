# Deployment

This app runs cleanly on free-tier cloud services by splitting each layer:

| Layer | Service |
|---|---|
| Frontend (Next.js) | Vercel |
| Backend API (FastAPI) | Render |
| Database (PostgreSQL + pgvector) | Supabase |
| Cache (Redis) | Upstash |

## 1. Supabase (PostgreSQL + pgvector)

1. Create a new project in Supabase.
2. Open **SQL Editor** and run:
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   ```
3. Go to **Project Settings -> Database -> Connection string -> URI**.
   - Prefer the **Session pooler** URI (IPv4 compatible, required on Render free tier).
   - Replace `[YOUR-PASSWORD]` with your database password.
   - Example: `postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require`
   - The backend automatically converts `postgres://` and `postgresql://` to `postgresql+psycopg://`.

## 2. Upstash (Redis)

1. Create a new Redis database in Upstash (pick a region close to your Render service).
2. Copy the **Redis URL** (`rediss://default:<token>@<host>.upstash.io:6379`).
3. If Redis is temporarily unavailable or unconfigured, `CacheService` falls back directly to PostgreSQL without failing requests.

## 3. Render (FastAPI Backend)

1. Push the repository to GitHub.
2. In Render, choose **New -> Web Service** (or **New -> Blueprint** to read `render.yaml`).
3. Configure:
   - **Root Directory:** `backend`
   - **Runtime:** Python 3 (`3.11.9`)
   - **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
   - **Start Command:** `alembic upgrade head && python scripts/seed_data.py && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/api/v1/health/live`
4. Set environment variables:
   - `APP_ENV=production`
   - `AUTO_CREATE_TABLES=false`
   - `DATABASE_URL=<Supabase Session pooler URI>`
   - `REDIS_URL=<Upstash rediss:// URI>`
   - `REDIS_ENABLED=true`
   - `SECRET_KEY=<long random string>`
   - `ALLOWED_ORIGINS=https://<your-vercel-app>.vercel.app,http://localhost:3000`
   - `EMBEDDING_DOWNLOAD_ENABLED=false` (recommended on Render's 512MB free tier; uses the deterministic 384-d fallback vectorizer)
   - `EMBEDDING_ALLOW_FALLBACK=true`
   - `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD`, `SEED_DEMO_USER_EMAIL`, `SEED_DEMO_USER_PASSWORD`
5. Deploy and verify `https://<your-render-url>.onrender.com/api/v1/health`.

> To run real `sentence-transformers/all-MiniLM-L6-v2` weights on Render, upgrade to an instance with >= 2GB RAM, add `pip install -r requirements-ml.txt` to the build command, and set `EMBEDDING_DOWNLOAD_ENABLED=true`.

## 4. Vercel (Next.js Frontend)

1. Import the GitHub repo in Vercel.
2. Set **Root Directory** to `frontend`.
3. Add environment variables:
   - `NEXT_PUBLIC_API_URL=https://<your-render-url>.onrender.com/api/v1`
   - `NEXT_PUBLIC_APP_NAME=ecom-reco-sys`
4. Deploy.
5. Copy the final `https://<your-project>.vercel.app` domain back into Render's `ALLOWED_ORIGINS` env var and redeploy Render if needed.

## Local Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

Optional profiles:
```bash
docker compose --profile monitoring up --build   # Prometheus (9090) + Grafana (3001)
docker compose --profile mlops up --build        # MLflow (5000)
```
