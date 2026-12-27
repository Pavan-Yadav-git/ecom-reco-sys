from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.analytics import UserEvent
from app.models.catalog import Product
from app.recommendation.base import BaseRecommender, RecommendationCandidate

EVENT_WEIGHTS: Dict[str, float] = {
    "product_view": 1.0,
    "product_click": 1.5,
    "recommendation_click": 2.0,
    "add_to_wishlist": 2.5,
    "add_to_cart": 4.0,
    "purchase": 8.0,
}


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_popularity_scores(
    db: Session,
    half_life_days: float = 14.0,
    window_days: Optional[int] = None,
    category_id: Optional[int] = None,
) -> Dict[int, Dict[str, float]]:
    """Compute time-decayed weighted popularity, recency, and purchase scores."""
    now = datetime.now(timezone.utc)
    lam = math.log(2.0) / max(half_life_days, 1.0)

    p_query = db.query(Product).filter(Product.is_active.is_(True), Product.stock_quantity > 0)
    if category_id is not None:
        p_query = p_query.filter(Product.category_id == category_id)
    products = {p.id: p for p in p_query.all()}
    if not products:
        return {}

    ev_query = db.query(UserEvent).filter(
        UserEvent.product_id.isnot(None),
        UserEvent.event_type.in_(list(EVENT_WEIGHTS.keys())),
    )
    events = ev_query.all()

    raw_pop: Dict[int, float] = defaultdict(float)
    raw_recent: Dict[int, float] = defaultdict(float)
    raw_sales: Dict[int, float] = defaultdict(float)

    for ev in events:
        pid = ev.product_id
        if pid not in products:
            continue
        age_days = max((now - _to_utc(ev.created_at)).total_seconds() / 86400.0, 0.0)
        if window_days is not None and age_days > window_days:
            continue
        w = EVENT_WEIGHTS.get(ev.event_type, 0.0)
        decayed = w * math.exp(-lam * age_days)
        raw_pop[pid] += decayed
        if age_days <= 7.0:
            raw_recent[pid] += w * math.exp(-math.log(2.0) / 3.0 * age_days)
        if ev.event_type == "purchase":
            raw_sales[pid] += 1.0

    # Combine with smoothed Bayesian rating prior so new well-rated items don't collapse to 0
    results: Dict[int, Dict[str, float]] = {}
    for pid, prod in products.items():
        created_age = max((now - _to_utc(prod.created_at)).total_seconds() / 86400.0, 0.0)
        freshness = math.exp(-created_age / 60.0)
        rating_signal = (prod.rating / 5.0) * math.log1p(max(prod.review_count, 0)) * 0.6
        pop_val = raw_pop.get(pid, 0.0) + rating_signal
        rec_val = raw_recent.get(pid, 0.0) + freshness * 1.5
        results[pid] = {
            "popularity": pop_val,
            "recency": rec_val,
            "purchases": raw_sales.get(pid, 0.0),
            "freshness": freshness,
        }
    return results


class PopularityRecommender(BaseRecommender):
    name = "popularity"

    def recommend(
        self,
        db: Session,
        limit: int = 12,
        user_id: Optional[int] = None,
        product_id: Optional[int] = None,
        exclude_ids: Optional[set[int]] = None,
        mode: str = "popular",
        category_id: Optional[int] = None,
    ) -> List[RecommendationCandidate]:
        excluded = set(exclude_ids or ())
        if product_id is not None:
            excluded.add(product_id)

        half_life = 7.0 if mode == "trending" else 21.0
        window = 14 if mode == "trending" else None
        scores = compute_popularity_scores(
            db, half_life_days=half_life, window_days=window, category_id=category_id
        )
        if not scores and mode == "trending":
            scores = compute_popularity_scores(db, half_life_days=30.0, category_id=category_id)

        metric_key = "recency" if mode == "trending" else "purchases" if mode == "best_selling" else "popularity"
        ranked = sorted(
            (
                (pid, data)
                for pid, data in scores.items()
                if pid not in excluded
            ),
            key=lambda kv: (kv[1][metric_key], kv[1]["popularity"]),
            reverse=True,
        )[:limit]

        max_val = max((data[metric_key] for _, data in ranked), default=1.0) or 1.0
        strategy_name = f"popularity_{mode}"
        candidates: List[RecommendationCandidate] = []
        for pid, data in ranked:
            norm = round(min(1.0, max(0.0, data[metric_key] / max_val)), 4)
            label = (
                "Trending right now from recent shopper activity"
                if mode == "trending"
                else "Best-selling product based on completed demo orders"
                if mode == "best_selling"
                else "Popular choice ranked by weighted views, carts, purchases, and ratings"
            )
            candidates.append(
                RecommendationCandidate(
                    product_id=pid,
                    score=norm,
                    strategy=strategy_name,
                    score_breakdown={
                        "popularity": round(norm, 4),
                        "recency": round(min(1.0, data["freshness"]), 4),
                    },
                    explanation=label,
                )
            )
        return candidates
