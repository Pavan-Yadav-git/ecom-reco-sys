from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.models.catalog import Product
from app.models.commerce import OrderItem
from app.recommendation.base import BaseRecommender, RecommendationCandidate
from app.recommendation.content_based import ContentBasedRecommender


class FrequentlyBoughtTogetherRecommender(BaseRecommender):
    """Association-rule recommender computing co-occurrence count, support, confidence, and lift."""

    name = "frequently_bought_together"

    def __init__(self, min_support_count: int = 2) -> None:
        self.min_support_count = max(1, min_support_count)

    def recommend(
        self,
        db: Session,
        limit: int = 6,
        user_id: Optional[int] = None,
        product_id: Optional[int] = None,
        exclude_ids: Optional[set[int]] = None,
    ) -> List[RecommendationCandidate]:
        if product_id is None:
            return []
        excluded = set(exclude_ids or ())
        excluded.add(product_id)

        rows = db.query(OrderItem.order_id, OrderItem.product_id).all()
        if not rows:
            return self._fallback(db, product_id, limit, excluded)

        baskets: Dict[int, Set[int]] = defaultdict(set)
        for oid, pid in rows:
            baskets[int(oid)].add(int(pid))

        total_baskets = len(baskets)
        if total_baskets == 0:
            return self._fallback(db, product_id, limit, excluded)

        item_baskets: Dict[int, int] = defaultdict(int)
        pair_baskets: Dict[int, int] = defaultdict(int)

        for items in baskets.values():
            for pid in items:
                item_baskets[pid] += 1
            if product_id in items:
                for other in items:
                    if other not in excluded:
                        pair_baskets[other] += 1

        src_count = item_baskets.get(product_id, 0)
        if src_count == 0 or not pair_baskets:
            return self._fallback(db, product_id, limit, excluded)

        active_ids = {
            r[0]
            for r in db.query(Product.id)
            .filter(Product.is_active.is_(True), Product.stock_quantity > 0)
            .all()
        }

        scored: List[RecommendationCandidate] = []
        for other, co_count in pair_baskets.items():
            if other not in active_ids or co_count < self.min_support_count:
                continue
            support = co_count / total_baskets
            confidence = co_count / src_count
            p_other = item_baskets[other] / total_baskets
            lift = confidence / p_other if p_other > 0 else 0.0
            # Composite association rank emphasizing confidence & lift
            rank_score = round(min(1.0, 0.55 * confidence + 0.45 * min(lift / 4.0, 1.0)), 4)
            scored.append(
                RecommendationCandidate(
                    product_id=other,
                    score=rank_score,
                    strategy="frequently_bought_together",
                    score_breakdown={
                        "confidence": round(confidence, 4),
                        "support": round(support, 4),
                        "lift": round(lift, 4),
                    },
                    association_metrics={
                        "co_occurrence_count": float(co_count),
                        "support": round(support, 4),
                        "confidence": round(confidence, 4),
                        "lift": round(lift, 4),
                    },
                    explanation=f"Frequently purchased together ({co_count} orders, {int(round(confidence * 100))}% co-purchase rate)",
                )
            )

        scored.sort(key=lambda c: (c.score, c.association_metrics["co_occurrence_count"]), reverse=True)
        if not scored:
            return self._fallback(db, product_id, limit, excluded)
        return scored[:limit]

    def _fallback(
        self, db: Session, product_id: int, limit: int, excluded: Set[int]
    ) -> List[RecommendationCandidate]:
        content = ContentBasedRecommender().recommend(
            db, limit=limit, product_id=product_id, exclude_ids=excluded, threshold=0.05
        )
        for c in content:
            c.strategy = "fbt_content_fallback"
            c.explanation = "Complementary alternative based on product similarity (insufficient co-purchase history)"
        return content
