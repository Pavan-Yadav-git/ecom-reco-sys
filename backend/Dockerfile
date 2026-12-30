FROM python:3.11-slim

# Set INSTALL_ML_DEPS=true only on hosts with >= 2 GB RAM that need live MiniLM inference.
ARG INSTALL_ML_DEPS=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    EMBEDDING_INFERENCE_ENABLED=false \
    EMBEDDING_DOWNLOAD_ENABLED=false \
    SEED_SKIP_EMBEDDINGS=true \
    AUTO_SEED=true \
    EMBEDDING_CACHE_DIR=/app/model_cache \
    MALLOC_ARENA_MAX=2

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-ml.txt ./
RUN pip install --upgrade pip && \
    pip install -r requirements.txt && \
    if [ "$INSTALL_ML_DEPS" = "true" ]; then pip install -r requirements-ml.txt; fi

COPY . .

RUN sed -i 's/\r$//' /app/start.sh && \
    chmod +x /app/start.sh && \
    useradd -m -u 1000 appuser && \
    mkdir -p /app/model_cache && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=20s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -f "http://localhost:${PORT:-8000}/api/v1/health/live" || exit 1

CMD ["/app/start.sh"]
