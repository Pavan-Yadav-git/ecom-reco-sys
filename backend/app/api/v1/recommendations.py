from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_optional_user, get_session_id
from app.core.errors import ForbiddenError, NotFoundError
from app.db.session import get_db
from app.models.analytics import RecommendationImpression, RecommendationRequest, UserEvent
from app.models.catalog import Brand, Category, Product
from app.models.user import User
from app.recommendation.hybrid import recommendation_service, serialize_product_summary
from app.schemas.common import (
    BrandOut,
    CategoryOut,
    HomeRecommendationsOut,
    RecommendationResponse,
)

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("/home", response_model=HomeRecommendationsOut)
def home_recommendations(
    limit: int = Query(default=8, ge=1, le=24),
    bypass_cache: bool = False,
    current_user: Optional[User] = Depends(get_optional_user),
    session_id: Optional[str] = Depends(get_session_id),
    db: Session = Depends(get_db),
):
    uid = current_user.id if current_user else None

    for_you = recommendation_service.get_personalized(
        db, user_id=uid, session_id=session_id, limit=limit, context="home_for_you", bypass_cache=bypass_cache
    )
    trending = recommendation_service.get_popularity(
        db, mode="trending", limit=limit, user_id=uid, session_id=session_id, bypass_cache=bypass_cache
    )
    best_selling = recommendation_service.get_popularity(
        db, mode="best_selling", limit=limit, user_id=uid, session_id=session_id, bypass_cache=bypass_cache
    )

    recently_viewed = []
    if uid is not None or session_id:
        ev_q = db.query(UserEvent.product_id).filter(
            UserEvent.event_type == "product_view", UserEvent.product_id.isnot(None)
        )
        ev_q = ev_q.filter(UserEvent.user_id == uid) if uid is not None else ev_q.filter(UserEvent.session_id == session_id)
        seen_ids: List[int] = []
        seen_set = set()
        for (pid,) in ev_q.order_by(UserEvent.created_at.desc()).limit(30).all():
            if pid is not None and pid not in seen_set:
                seen_set.add(int(pid))
                seen_ids.append(int(pid))
            if len(seen_ids) >= 6:
                break
        if seen_ids:
            prods = (
                db.query(Product)
                .options(joinedload(Product.category), joinedload(Product.brand), joinedload(Product.images))
                .filter(Product.id.in_(seen_ids), Product.is_active.is_(True))
                .all()
            )
            by_id = {p.id: p for p in prods}
            recently_viewed = [serialize_product_summary(by_id[i]) for i in seen_ids if i in by_id]

    cat_counts = dict(
        db.query(Product.category_id, func.count(Product.id))
        .filter(Product.is_active.is_(True))
        .group_by(Product.category_id)
        .all()
    )
    categories = db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.name.asc()).limit(8).all()

    brand_counts = dict(
        db.query(Product.brand_id, func.count(Product.id))
        .filter(Product.is_active.is_(True))
        .group_by(Product.brand_id)
        .all()
    )
    brands = db.query(Brand).filter(Brand.is_featured.is_(True)).order_by(Brand.name.asc()).limit(8).all()

    return HomeRecommendationsOut(
        recommended_for_you=RecommendationResponse(**for_you),
        trending=RecommendationResponse(**trending),
        best_selling=RecommendationResponse(**best_selling),
        recently_viewed=recently_viewed,
        featured_categories=[
            CategoryOut(
                id=c.id,
                name=c.name,
                slug=c.slug,
                description=c.description,
                parent_id=c.parent_id,
                is_active=c.is_active,
                product_count=int(cat_counts.get(c.id, 0)),
            )
            for c in categories
        ],
        featured_brands=[
            BrandOut(
                id=b.id,
                name=b.name,
                slug=b.slug,
                description=b.description,
                is_featured=b.is_featured,
                product_count=int(brand_counts.get(b.id, 0)),
            )
            for b in brands
        ],
    )


@router.get("/users/{user_id}", response_model=RecommendationResponse)
def user_recommendations(
    user_id: int,
    limit: int = Query(default=12, ge=1, le=40),
    bypass_cache: bool = False,
    current_user: Optional[User] = Depends(get_optional_user),
    session_id: Optional[str] = Depends(get_session_id),
    db: Session = Depends(get_db),
):
    # Prevent reading another customer's personalized profile unless admin
    if current_user is not None:
        is_admin = current_user.role is not None and current_user.role.name.lower() == "admin"
        if current_user.id != user_id and not is_admin:
            raise ForbiddenError("Cannot access another user's personalized recommendations")
    return recommendation_service.get_personalized(
        db, user_id=user_id, session_id=session_id, limit=limit, context="user_personalized", bypass_cache=bypass_cache
    )


@router.get("/products/{product_id}/similar", response_model=RecommendationResponse)
def similar_products(
    product_id: int,
    limit: int = Query(default=8, ge=1, le=24),
    current_user: Optional[User] = Depends(get_optional_user),
    session_id: Optional[str] = Depends(get_session_id),
    db: Session = Depends(get_db),
):
    exists = db.query(Product.id).filter(Product.id == product_id).first()
    if exists is None:
        raise NotFoundError("Product not found")
    return recommendation_service.get_similar_products(
        db,
        product_id=product_id,
        limit=limit,
        user_id=current_user.id if current_user else None,
        session_id=session_id,
    )


@router.get("/products/{product_id}/frequently-bought-together", response_model=RecommendationResponse)
def frequently_bought_together(
    product_id: int,
    limit: int = Query(default=6, ge=1, le=12),
    current_user: Optional[User] = Depends(get_optional_user),
    session_id: Optional[str] = Depends(get_session_id),
    db: Session = Depends(get_db),
):
    exists = db.query(Product.id).filter(Product.id == product_id).first()
    if exists is None:
        raise NotFoundError("Product not found")
    return recommendation_service.get_frequently_bought_together(
        db,
        product_id=product_id,
        limit=limit,
        user_id=current_user.id if current_user else None,
        session_id=session_id,
    )


@router.get("/products/{product_id}/also-viewed", response_model=RecommendationResponse)
def customers_also_viewed(
    product_id: int,
    limit: int = Query(default=6, ge=1, le=12),
    current_user: Optional[User] = Depends(get_optional_user),
    session_id: Optional[str] = Depends(get_session_id),
    db: Session = Depends(get_db),
):
    exists = db.query(Product.id).filter(Product.id == product_id).first()
    if exists is None:
        raise NotFoundError("Product not found")
    return recommendation_service.get_customers_also_viewed(
        db,
        product_id=product_id,
        limit=limit,
        user_id=current_user.id if current_user else None,
        session_id=session_id,
    )


@router.get("/trending", response_model=RecommendationResponse)
def trending_products(
    limit: int = Query(default=12, ge=1, le=40),
    category_id: Optional[int] = None,
    bypass_cache: bool = False,
    current_user: Optional[User] = Depends(get_optional_user),
    session_id: Optional[str] = Depends(get_session_id),
    db: Session = Depends(get_db),
):
    return recommendation_service.get_popularity(
        db,
        mode="trending",
        limit=limit,
        category_id=category_id,
        user_id=current_user.id if current_user else None,
        session_id=session_id,
        bypass_cache=bypass_cache,
    )


@router.get("/popular", response_model=RecommendationResponse)
def popular_products(
    limit: int = Query(default=12, ge=1, le=40),
    category_id: Optional[int] = None,
    bypass_cache: bool = False,
    current_user: Optional[User] = Depends(get_optional_user),
    session_id: Optional[str] = Depends(get_session_id),
    db: Session = Depends(get_db),
):
    return recommendation_service.get_popularity(
        db,
        mode="popular",
        limit=limit,
        category_id=category_id,
        user_id=current_user.id if current_user else None,
        session_id=session_id,
        bypass_cache=bypass_cache,
    )


@router.get("/explanations/{recommendation_id}")
def recommendation_explanations(recommendation_id: str, db: Session = Depends(get_db)):
    req = (
        db.query(RecommendationRequest)
        .filter(RecommendationRequest.id == recommendation_id)
        .first()
    )
    if req is None:
        raise NotFoundError("Recommendation request not found")
    impressions = (
        db.query(RecommendationImpression)
        .filter(RecommendationImpression.request_id == recommendation_id)
        .order_by(RecommendationImpression.position.asc())
        .all()
    )
    return {
        "recommendation_id": req.id,
        "context": req.context,
        "strategy": req.strategy,
        "source_product_id": req.source_product_id,
        "config_snapshot": req.config_snapshot,
        "created_at": req.created_at.isoformat(),
        "items": [
            {
                "product_id": imp.product_id,
                "position": imp.position,
                "score": imp.score,
                "strategy": imp.strategy,
                "explanation": imp.explanation,
                "score_breakdown": imp.score_breakdown,
            }
            for imp in impressions
        ],
    }
