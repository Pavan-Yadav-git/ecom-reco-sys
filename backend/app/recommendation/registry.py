from __future__ import annotations

from typing import Dict, Type

from app.recommendation.base import BaseRecommender
from app.recommendation.co_occurrence import FrequentlyBoughtTogetherRecommender
from app.recommendation.content_based import ContentBasedRecommender
from app.recommendation.item_similarity import ItemSimilarityRecommender
from app.recommendation.popularity import PopularityRecommender

RECOMMENDER_REGISTRY: Dict[str, Type[BaseRecommender]] = {
    "popularity": PopularityRecommender,
    "content_based": ContentBasedRecommender,
    "item_similarity": ItemSimilarityRecommender,
    "frequently_bought_together": FrequentlyBoughtTogetherRecommender,
}

FUTURE_ADAPTERS = {
    "implicit_als": "app.recommendation.adapters.implicit_adapter.ImplicitALSAdapter",
    "lightfm": "app.recommendation.adapters.lightfm_adapter.LightFMAdapter",
    "xgboost_ranker": "app.recommendation.adapters.xgboost_adapter.XGBoostRankerAdapter",
}
