from __future__ import annotations

import math
from collections import defaultdict
from typing import Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.models.analytics import UserEvent
from app.models.catalog import Product
from app.recommendation.base import BaseRecommender, RecommendationCandidate


def compute_item_cooccurrence(
    db: Session,
    seed_product_ids: Set[int],
    min_support: int = 2,
) -> Dict[int, float]:
    """Compute cosine-normalized item-to-item interaction co-occurrence scores."""
    if not seed_product_ids:
        return {}
    events = (
        db.query(UserEvent.user_id, UserEvent.session_id, UserEvent.product_id)
        .filter(
            UserEvent.product_id.isnot(None),
            UserEvent.event_type.in_(
                ["product_view", "product_click", "recommendation_click", "add_to_cart", "purchase"]
            ),
        )
        .all()
    )
    if not events:
        return {}

    sessions: Dict[str, Set[int]] = defaultdict(set)
    for uid, sid, pid in events:
        key = f"u:{uid}" if uid is not None else f"s:{sid}" if sid else None
        if key and pid is not None:
            sessions[key].add(int(pid))

    item_counts: Dict[int, int] = defaultdict(int)
    pair_counts: Dict[int, int] = defaultdict(int)
    for items in sessions.values():
        for pid in items:
            item_counts[pid] += 1
        overlap = items & seed_product_ids
        if not overlap:
            continue
        for other in items:
            if other in seed_product_ids:
                continue
            pair_counts[other] += len(overlap)

    if not pair_counts:
        return {}

    active_ids = {
        r[0]
        for r in db.query(Product.id)
        .filter(Product.is_active.is_(True), Product.stock_quantity > 0)
        .all()
    }
    seed_norm = sum(math.sqrt(max(item_counts.get(s, 1), 1)) for s in seed_product_ids) / max(
        len(seed_product_ids), 1
    )

    scores: Dict[int, float] = {}
    for other, cnt in pair_counts.items():
        if cnt < min_support or other not in active_ids:
            continue
        denom = math.sqrt(max(item_counts.get(other, 1), 1)) * max(seed_norm, 1.0)
        scores[other] = float(cnt / denom)
    return scores


class ItemSimilarityRecommender(BaseRecommender):
    name = "item_similarity"

    def recommend(
        self,
        db: Session,
        limit: int = 12,
        user_id: Optional[int] = None,
        product_id: Optional[int] = None,
        exclude_ids: Optional[set[int]] = None,
        min_support: int = 2,
    ) -> List[RecommendationCandidate]:
        if product_id is None:
            return []
        excluded = set(exclude_ids or ())
        excluded.add(product_id)

        raw = compute_item_cooccurrence(db, {product_id}, min_support=min_support)
        ranked = sorted(
            ((pid, sc) for pid, sc in raw.items() if pid not in excluded),
            key=lambda kv: kv[1],
            reverse=True,
        )[:limit]
        max_sc = max((sc for _, sc in ranked), default=1.0) or 1.0
        return [
            RecommendationCandidate(
                product_id=pid,
                score=round(min(1.0, sc / max_sc), 4),
                strategy="item_similarity",
                score_breakdown={"cooccurrence": round(min(1.0, sc / max_sc), 4)},
                explanation="Customers who viewed this item also viewed this",
            )
            for pid, sc in ranked
        ]
