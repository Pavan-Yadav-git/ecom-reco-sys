"""Optional future extension interface for Implicit ALS collaborative filtering.

Not required or imported during MVP runtime.
"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session

from app.recommendation.base import BaseRecommender, RecommendationCandidate


class ImplicitALSAdapter(BaseRecommender):
    name = "implicit_als_adapter"

    def __init__(self, factors: int = 64, regularization: float = 0.01) -> None:
        self.factors = factors
        self.regularization = regularization
        self.is_trained = False

    def recommend(
        self,
        db: Session,
        limit: int = 12,
        user_id: Optional[int] = None,
        product_id: Optional[int] = None,
        exclude_ids: Optional[set[int]] = None,
    ) -> List[RecommendationCandidate]:
        raise NotImplementedError(
            "Implicit ALS is an optional future extension and is not enabled in MVP."
        )
