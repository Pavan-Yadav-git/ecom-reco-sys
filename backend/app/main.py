from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import admin, auth, catalog, commerce, events, health, recommendations, search, users
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.base import Base
from app.db.session import engine
from app import models  # noqa: F401 - register ORM metadata

configure_logging()
logger = logging.getLogger("ecom_reco_sys.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting %s (env=%s, llm_enabled=false)", settings.app_name, settings.app_env)
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    app = FastAPI(
        title="ecom-reco-sys API",
        description=(
            "E-commerce recommendation API using pretrained "
            "sentence-transformers/all-MiniLM-L6-v2 embeddings (384-d) "
            "and deterministic ranking algorithms. No LLM is used."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Response-Time-Ms"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    prefix = settings.api_v1_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(users.router, prefix=prefix)
    app.include_router(catalog.router, prefix=prefix)
    app.include_router(search.router, prefix=prefix)
    app.include_router(commerce.router, prefix=prefix)
    app.include_router(events.router, prefix=prefix)
    app.include_router(recommendations.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)

    @app.get("/", tags=["root"])
    def root():
        return {
            "service": settings.app_name,
            "version": "1.0.0",
            "docs": "/docs",
            "health": f"{prefix}/health",
            "llm_enabled": False,
        }

    return app


app = create_app()
