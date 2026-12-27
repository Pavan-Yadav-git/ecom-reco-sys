from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.orm import Session, joinedload

from app.analytics.mlflow_tracker import mlflow_tracker
from app.api.deps import get_or_create_reco_config, require_admin
from app.core.errors import ConflictError, NotFoundError
from app.db.session import SessionLocal, get_db
from app.embeddings.service import embedding_service
from app.models.catalog import Brand, Category, Product, ProductImage
from app.models.user import User
from app.recommendation.evaluation import run_offline_evaluation
from app.recommendation.hybrid import serialize_product_summary
from app.schemas.common import (
    CategoryCreate,
    CategoryOut,
    ProductCreate,
    ProductSummaryOut,
    ProductUpdate,
    RecommendationConfigOut,
    RecommendationConfigUpdate,
)
from app.services.analytics_service import (
    get_model_monitoring,
    get_overview_analytics,
    get_recommendation_analytics,
    get_user_analytics,
)
from app.services.cache_service import cache_service
from app.services.ingestion_service import slugify

router = APIRouter(tags=["admin-analytics"])


def _bg_embed_product(product_id: int) -> None:
    db = SessionLocal()
    try:
        embedding_service.generate_for_products(db, product_ids=[product_id])
    except Exception:
        # Leave product active without failing request when inference is unavailable.
        pass
    finally:
        db.close()


# --- Analytics (Admin Only) ---
@router.get("/analytics/overview")
def analytics_overview(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return get_overview_analytics(db)


@router.get("/analytics/recommendations")
def analytics_recommendations(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return get_recommendation_analytics(db)


@router.get("/analytics/users")
def analytics_users(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return get_user_analytics(db)


@router.get("/analytics/models")
def analytics_models(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return get_model_monitoring(db)


# --- Admin Config ---
@router.get("/admin/config", response_model=RecommendationConfigOut)
def get_config(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return get_or_create_reco_config(db)


@router.patch("/admin/config", response_model=RecommendationConfigOut)
def update_config(
    payload: RecommendationConfigUpdate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    cfg = get_or_create_reco_config(db)
    data = payload.model_dump(exclude_unset=True)
    for key, val in data.items():
        setattr(cfg, key, val)
    db.commit()
    db.refresh(cfg)
    cache_service.invalidate_recommendations()
    return cfg


# --- Admin Catalog Management ---
@router.post("/admin/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    slug = slugify(payload.slug or payload.name)
    if db.query(Category).filter(Category.slug == slug).first() is not None:
        raise ConflictError("Category with this slug already exists")
    cat = Category(
        name=payload.name.strip(),
        slug=slug,
        description=payload.description,
        parent_id=payload.parent_id,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return CategoryOut(
        id=cat.id,
        name=cat.name,
        slug=cat.slug,
        description=cat.description,
        parent_id=cat.parent_id,
        is_active=cat.is_active,
        product_count=0,
    )


@router.post("/admin/products", response_model=ProductSummaryOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    background_tasks: BackgroundTasks,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.query(Product).filter(Product.sku == payload.sku).first() is not None:
        raise ConflictError("Product SKU already exists")
    if db.query(Category).filter(Category.id == payload.category_id).first() is None:
        raise NotFoundError("Category not found")
    if db.query(Brand).filter(Brand.id == payload.brand_id).first() is None:
        raise NotFoundError("Brand not found")

    slug = f"{slugify(payload.title)}-{uuid.uuid4().hex[:6]}"
    prod = Product(
        sku=payload.sku.strip(),
        slug=slug,
        title=payload.title.strip(),
        description=payload.description.strip(),
        price=round(payload.price, 2),
        discount_percent=round(payload.discount_percent, 2),
        stock_quantity=payload.stock_quantity,
        category_id=payload.category_id,
        brand_id=payload.brand_id,
        attributes=payload.attributes,
        tags=payload.tags,
        is_active=payload.is_active,
    )
    db.add(prod)
    db.flush()
    if payload.image_url:
        db.add(
            ProductImage(
                product_id=prod.id,
                image_url=payload.image_url,
                alt_text=prod.title,
                is_primary=True,
                sort_order=0,
            )
        )
    db.commit()
    background_tasks.add_task(_bg_embed_product, prod.id)
    cache_service.invalidate_catalog()

    hydrated = (
        db.query(Product)
        .options(joinedload(Product.category), joinedload(Product.brand), joinedload(Product.images))
        .filter(Product.id == prod.id)
        .first()
    )
    return serialize_product_summary(hydrated)


@router.patch("/admin/products/{product_id}", response_model=ProductSummaryOut)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    background_tasks: BackgroundTasks,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if prod is None:
        raise NotFoundError("Product not found")
    updates = payload.model_dump(exclude_unset=True)
    text_changed = any(k in updates for k in ("title", "description", "category_id", "brand_id", "attributes", "tags"))
    for key, val in updates.items():
        setattr(prod, key, val)
    db.commit()
    if text_changed:
        background_tasks.add_task(_bg_embed_product, prod.id)
    cache_service.invalidate_catalog()

    hydrated = (
        db.query(Product)
        .options(joinedload(Product.category), joinedload(Product.brand), joinedload(Product.images))
        .filter(Product.id == prod.id)
        .first()
    )
    return serialize_product_summary(hydrated)


@router.delete("/admin/products/{product_id}")
def delete_product(
    product_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if prod is None:
        raise NotFoundError("Product not found")
    # Soft-deactivate to preserve historical order integrity
    prod.is_active = False
    db.commit()
    cache_service.invalidate_catalog()
    return {"status": "deactivated", "product_id": product_id}


@router.post("/admin/embeddings/sync")
def sync_embeddings(
    force: bool = False,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    result = embedding_service.generate_for_products(db, force=force)
    run_id = mlflow_tracker.log_embedding_run(
        result["model_info"], result["generated"], result["skipped"]
    )
    cache_service.invalidate_recommendations()
    result["mlflow_run_id"] = run_id
    return result


@router.post("/admin/evaluation/run")
def evaluate_recommendations(
    k: int = Query(default=10, ge=1, le=25),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    report = run_offline_evaluation(db, k=k)
    cfg = get_or_create_reco_config(db)
    run_id = mlflow_tracker.log_evaluation_report(
        report,
        {
            "content_weight": cfg.content_weight,
            "popularity_weight": cfg.popularity_weight,
            "cooccurrence_weight": cfg.cooccurrence_weight,
            "recency_weight": cfg.recency_weight,
        },
    )
    report["mlflow_run_id"] = run_id
    return report
