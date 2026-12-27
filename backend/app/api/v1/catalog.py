from __future__ import annotations

import math
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models.catalog import Brand, Category, Product
from app.recommendation.hybrid import serialize_product_summary
from app.schemas.common import (
    BrandOut,
    CategoryOut,
    PaginatedResponse,
    ProductDetailOut,
    ProductImageOut,
    ProductSummaryOut,
)

router = APIRouter(tags=["catalog"])


@router.get("/categories", response_model=List[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    counts = dict(
        db.query(Product.category_id, func.count(Product.id))
        .filter(Product.is_active.is_(True))
        .group_by(Product.category_id)
        .all()
    )
    cats = db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.name.asc()).all()
    return [
        CategoryOut(
            id=c.id,
            name=c.name,
            slug=c.slug,
            description=c.description,
            parent_id=c.parent_id,
            is_active=c.is_active,
            product_count=int(counts.get(c.id, 0)),
        )
        for c in cats
    ]


@router.get("/brands", response_model=List[BrandOut])
def list_brands(featured_only: bool = False, db: Session = Depends(get_db)):
    counts = dict(
        db.query(Product.brand_id, func.count(Product.id))
        .filter(Product.is_active.is_(True))
        .group_by(Product.brand_id)
        .all()
    )
    q = db.query(Brand)
    if featured_only:
        q = q.filter(Brand.is_featured.is_(True))
    brands = q.order_by(Brand.name.asc()).all()
    return [
        BrandOut(
            id=b.id,
            name=b.name,
            slug=b.slug,
            description=b.description,
            is_featured=b.is_featured,
            product_count=int(counts.get(b.id, 0)),
        )
        for b in brands
    ]


@router.get("/products", response_model=PaginatedResponse[ProductSummaryOut])
def list_products(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=60),
    category: Optional[str] = None,
    brand: Optional[str] = None,
    q: Optional[str] = None,
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    in_stock: bool = False,
    on_sale: bool = False,
    sort: str = Query(default="popularity"),
    include_inactive: bool = False,
    db: Session = Depends(get_db),
):
    query = db.query(Product).options(
        joinedload(Product.category),
        joinedload(Product.brand),
        joinedload(Product.images),
    )
    if not include_inactive:
        query = query.filter(Product.is_active.is_(True))
    if category:
        query = query.join(Category, Product.category_id == Category.id).filter(
            Category.slug == category
        )
    if brand:
        query = query.join(Brand, Product.brand_id == Brand.id).filter(Brand.slug == brand)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(
            Product.title.ilike(pattern) | Product.description.ilike(pattern) | Product.sku.ilike(pattern)
        )
    if min_price is not None:
        query = query.filter(Product.price >= min_price)
    if max_price is not None:
        query = query.filter(Product.price <= max_price)
    if min_rating is not None:
        query = query.filter(Product.rating >= min_rating)
    if in_stock:
        query = query.filter(Product.stock_quantity > 0)
    if on_sale:
        query = query.filter(Product.discount_percent > 0)

    if sort == "price_asc":
        query = query.order_by(Product.price.asc())
    elif sort == "price_desc":
        query = query.order_by(Product.price.desc())
    elif sort == "newest":
        query = query.order_by(Product.created_at.desc())
    elif sort == "rating":
        query = query.order_by(Product.rating.desc(), Product.review_count.desc())
    else:
        query = query.order_by(Product.review_count.desc(), Product.rating.desc())

    total = query.count()
    total_pages = max(1, math.ceil(total / float(page_size))) if total > 0 else 1
    page_clamped = min(page, total_pages)
    rows = query.offset((page_clamped - 1) * page_size).limit(page_size).all()
    return PaginatedResponse(
        items=[serialize_product_summary(p) for p in rows],
        total=total,
        page=page_clamped,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/products/{product_ref}", response_model=ProductDetailOut)
def get_product(product_ref: str, db: Session = Depends(get_db)):
    q = db.query(Product).options(
        joinedload(Product.category),
        joinedload(Product.brand),
        joinedload(Product.images),
        joinedload(Product.embedding),
    )
    if product_ref.isdigit():
        prod = q.filter(Product.id == int(product_ref)).first()
    else:
        prod = q.filter(Product.slug == product_ref).first()

    if prod is None:
        raise NotFoundError("Product not found")

    summary = serialize_product_summary(prod)
    return ProductDetailOut(
        **summary,
        description=prod.description,
        attributes=prod.attributes or {},
        tags=prod.tags or [],
        images=[ProductImageOut.model_validate(img) for img in prod.images],
        has_embedding=prod.embedding is not None,
        embedding_model=prod.embedding.model_name if prod.embedding else None,
    )
