from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.embeddings.service import embedding_service
from app.monitoring.metrics import prometheus_payload
from app.services.cache_service import cache_service

router = APIRouter(tags=["health"])


@router.get("/health/live")
def liveness():
    return {
        "status": "ok",
        "service": settings.app_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/ready")
@router.get("/health")
def readiness(db: Session = Depends(get_db)):
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"

    redis_ok = cache_service.ping()
    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "service": settings.app_name,
        "environment": settings.app_env,
        "database": {
            "status": db_status,
            "dialect": db.bind.dialect.name if db.bind is not None else "unknown",
        },
        "redis": {
            "enabled": settings.redis_enabled,
            "status": "connected" if redis_ok else "unavailable_fallback",
        },
        "embeddings": embedding_service.info,
        "llm_enabled": False,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/metrics", include_in_schema=False)
def metrics():
    payload, content_type = prometheus_payload()
    return Response(content=payload, media_type=content_type)
