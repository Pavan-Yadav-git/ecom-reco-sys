from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from sqlalchemy.orm import Session


@dataclass
class RecommendationCandidate:
    product_id: int
    score: float
    strategy: str
    score_breakdown: Dict[str, float] = field(default_factory=dict)
    explanation: str = ""
    association_metrics: Optional[Dict[str, float]] = None


class BaseRecommender(ABC):
    name: str = "base"

    @abstractmethod
    def recommend(
        self,
        db: Session,
        limit: int = 12,
        user_id: Optional[int] = None,
        product_id: Optional[int] = None,
        exclude_ids: Optional[set[int]] = None,
    ) -> List[RecommendationCandidate]:
        raise NotImplementedError
