"""Optional future extension interface for XGBoost learning-to-rank reranker.

Not required or imported during MVP runtime.
"""
from __future__ import annotations

from typing import List

from app.recommendation.base import RecommendationCandidate


class XGBoostRankerAdapter:
    name = "xgboost_ranker_adapter"

    def __init__(self) -> None:
        self.is_trained = False

    def rerank(self, candidates: List[RecommendationCandidate]) -> List[RecommendationCandidate]:
        raise NotImplementedError(
            "XGBoost learning-to-rank is an optional future extension and is not enabled in MVP."
        )
