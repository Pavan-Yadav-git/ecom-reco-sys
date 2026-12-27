from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.embeddings.service import embedding_service
from app.models.analytics import (
    ModelRegistry,
    RecommendationClick,
    RecommendationImpression,
    RecommendationRequest,
    SearchLog,
    UserEvent,
)
from app.models.catalog import Category, Product, ProductEmbedding
from app.models.commerce import Order, OrderItem
from app.models.user import User
from app.monitoring.metrics import metrics_store
from app.services.cache_service import cache_service


def get_overview_analytics(db: Session) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    last_30d = now - timedelta(days=30)

    total_customers = db.query(func.count(User.id)).scalar() or 0
    total_products = db.query(func.count(Product.id)).scalar() or 0
    active_products = db.query(func.count(Product.id)).filter(Product.is_active.is_(True)).scalar() or 0
    total_orders = db.query(func.count(Order.id)).scalar() or 0
    total_revenue = float(db.query(func.coalesce(func.sum(Order.total_amount), 0.0)).scalar() or 0.0)
    total_reco_requests = db.query(func.count(RecommendationRequest.id)).scalar() or 0
    total_reco_impressions = db.query(func.count(RecommendationImpression.id)).scalar() or 0
    total_reco_clicks = db.query(func.count(RecommendationClick.id)).scalar() or 0

    active_users_30d = (
        db.query(func.count(func.distinct(UserEvent.user_id)))
        .filter(UserEvent.user_id.isnot(None), UserEvent.created_at >= last_30d)
        .scalar()
        or 0
    )

    # Daily catalog growth (recent products)
    new_products_30d = (
        db.query(func.count(Product.id)).filter(Product.created_at >= last_30d).scalar() or 0
    )

    # Daily revenue & orders trend (last 14 days grouped in Python for cross-dialect safety)
    orders_recent = db.query(Order.created_at, Order.total_amount).order_by(Order.created_at.asc()).all()
    by_day: Dict[str, Dict[str, float]] = {}
    for ts, amt in orders_recent:
        day = ts.strftime("%Y-%m-%d")
        bucket = by_day.setdefault(day, {"orders": 0, "revenue": 0.0})
        bucket["orders"] += 1
        bucket["revenue"] = round(bucket["revenue"] + float(amt), 2)
    order_trend = [{"date": d, **vals} for d, vals in sorted(by_day.items())[-14:]]

    return {
        "total_customers": int(total_customers),
        "total_products": int(total_products),
        "active_products": int(active_products),
        "new_products_30d": int(new_products_30d),
        "total_orders": int(total_orders),
        "total_demo_revenue": round(total_revenue, 2),
        "total_recommendation_requests": int(total_reco_requests),
        "total_recommendation_impressions": int(total_reco_impressions),
        "total_recommendation_clicks": int(total_reco_clicks),
        "active_users_30d": int(active_users_30d),
        "order_trend": order_trend,
    }


def get_recommendation_analytics(db: Session) -> Dict[str, Any]:
    impressions = int(db.query(func.count(RecommendationImpression.id)).scalar() or 0)
    clicks = int(db.query(func.count(RecommendationClick.id)).scalar() or 0)
    ctr = round(clicks / impressions, 4) if impressions > 0 else None

    # Conversion: distinct clicked (user, product) pairs that subsequently appear in orders
    clicked_pairs = (
        db.query(RecommendationClick.user_id, RecommendationClick.product_id)
        .filter(RecommendationClick.user_id.isnot(None))
        .distinct()
        .all()
    )
    purchased_pairs = set(
        db.query(Order.user_id, OrderItem.product_id)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .distinct()
        .all()
    )
    converted_count = sum(1 for pair in clicked_pairs if pair in purchased_pairs)
    conversion_rate = (
        round(converted_count / len(clicked_pairs), 4) if clicked_pairs else None
    )

    most_recommended = (
        db.query(
            Product.id,
            Product.title,
            func.count(RecommendationImpression.id).label("impressions"),
        )
        .join(RecommendationImpression, RecommendationImpression.product_id == Product.id)
        .group_by(Product.id, Product.title)
        .order_by(func.count(RecommendationImpression.id).desc())
        .limit(10)
        .all()
    )

    most_clicked = (
        db.query(
            Product.id,
            Product.title,
            func.count(RecommendationClick.id).label("clicks"),
        )
        .join(RecommendationClick, RecommendationClick.product_id == Product.id)
        .group_by(Product.id, Product.title)
        .order_by(func.count(RecommendationClick.id).desc())
        .limit(10)
        .all()
    )

    strategy_stats = (
        db.query(
            RecommendationRequest.strategy,
            func.count(RecommendationRequest.id).label("requests"),
            func.avg(RecommendationRequest.latency_ms).label("avg_latency_ms"),
        )
        .group_by(RecommendationRequest.strategy)
        .order_by(func.count(RecommendationRequest.id).desc())
        .all()
    )

    category_stats = (
        db.query(
            Category.name,
            func.count(RecommendationImpression.id).label("impressions"),
        )
        .join(Product, Product.category_id == Category.id)
        .join(RecommendationImpression, RecommendationImpression.product_id == Product.id)
        .group_by(Category.name)
        .order_by(func.count(RecommendationImpression.id).desc())
        .limit(10)
        .all()
    )

    return {
        "impressions": impressions,
        "clicks": clicks,
        "ctr": ctr,
        "attributed_conversions": converted_count,
        "conversion_rate": conversion_rate,
        "most_recommended_products": [
            {"product_id": int(r[0]), "title": r[1], "impressions": int(r[2])}
            for r in most_recommended
        ],
        "most_clicked_products": [
            {"product_id": int(r[0]), "title": r[1], "clicks": int(r[2])}
            for r in most_clicked
        ],
        "strategies": [
            {
                "strategy": r[0],
                "requests": int(r[1]),
                "avg_latency_ms": round(float(r[2] or 0.0), 2),
            }
            for r in strategy_stats
        ],
        "category_breakdown": [
            {"category": r[0], "impressions": int(r[1])} for r in category_stats
        ],
    }


def get_user_analytics(db: Session) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    last_30d = now - timedelta(days=30)

    total_users = int(db.query(func.count(User.id)).scalar() or 0)
    new_users = int(db.query(func.count(User.id)).filter(User.created_at >= last_30d).scalar() or 0)

    order_counts = (
        db.query(Order.user_id, func.count(Order.id).label("cnt"))
        .group_by(Order.user_id)
        .all()
    )
    returning_customers = sum(1 for _, cnt in order_counts if cnt >= 2)

    viewed_cats = (
        db.query(Category.name, func.count(UserEvent.id).label("views"))
        .join(Product, Product.category_id == Category.id)
        .join(UserEvent, UserEvent.product_id == Product.id)
        .filter(UserEvent.event_type == "product_view")
        .group_by(Category.name)
        .order_by(func.count(UserEvent.id).desc())
        .limit(8)
        .all()
    )

    popular_searches = (
        db.query(SearchLog.query, func.count(SearchLog.id).label("count"))
        .group_by(SearchLog.query)
        .order_by(func.count(SearchLog.id).desc())
        .limit(10)
        .all()
    )

    event_breakdown = (
        db.query(UserEvent.event_type, func.count(UserEvent.id).label("count"))
        .group_by(UserEvent.event_type)
        .order_by(func.count(UserEvent.id).desc())
        .all()
    )

    return {
        "total_customers": total_users,
        "new_customers_30d": new_users,
        "returning_customers": returning_customers,
        "most_viewed_categories": [
            {"category": r[0], "views": int(r[1])} for r in viewed_cats
        ],
        "popular_search_terms": [
            {"query": r[0], "count": int(r[1])} for r in popular_searches
        ],
        "event_breakdown": [
            {"event_type": r[0], "count": int(r[1])} for r in event_breakdown
        ],
    }


def get_model_monitoring(db: Session) -> Dict[str, Any]:
    total_products = int(db.query(func.count(Product.id)).scalar() or 0)
    embedded_products = int(db.query(func.count(ProductEmbedding.id)).scalar() or 0)
    fallback_embeddings = int(
        db.query(func.count(ProductEmbedding.id))
        .filter(ProductEmbedding.is_fallback.is_(True))
        .scalar()
        or 0
    )
    registry_entries = db.query(ModelRegistry).order_by(ModelRegistry.updated_at.desc()).all()
    last_update = max(
        (e.last_embedding_update for e in registry_entries if e.last_embedding_update is not None),
        default=None,
    )

    return {
        "embedding_service": embedding_service.info,
        "cache_status": cache_service.status,
        "embeddings_coverage": {
            "total_products": total_products,
            "embedded_products": embedded_products,
            "coverage_ratio": round(embedded_products / total_products, 4) if total_products else 0.0,
            "fallback_embeddings": fallback_embeddings,
            "last_embedding_update": last_update.isoformat() if last_update else None,
        },
        "runtime_metrics": metrics_store.snapshot(),
        "registered_models": [
            {
                "name": e.name,
                "version": e.version,
                "model_type": e.model_type,
                "dimension": e.dimension,
                "status": e.status,
                "is_active": e.is_active,
                "is_fallback": e.is_fallback,
                "load_time_ms": e.load_time_ms,
                "notes": e.notes,
                "last_embedding_update": e.last_embedding_update.isoformat()
                if e.last_embedding_update
                else None,
            }
            for e in registry_entries
        ],
    }
