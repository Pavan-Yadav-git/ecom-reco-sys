"""Optional future extension interface for LightFM hybrid matrix factorization.

Not required or imported during MVP runtime.
"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session

from app.recommendation.base import BaseRecommender, RecommendationCandidate


class LightFMAdapter(BaseRecommender):
    name = "lightfm_adapter"

    def __init__(self, no_components: int = 32, loss: str = "warp") -> None:
        self.no_components = no_components
        self.loss = loss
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
            "LightFM is an optional future extension and is not enabled in MVP."
        )
