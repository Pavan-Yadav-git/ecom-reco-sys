# Recommendation Engine (`ecom-reco-sys`)

The recommendation engine lives as an independent modular package at `backend/app/recommendation/`.

## Algorithms Implemented

| Module | Strategy | Cold-Start Behavior |
|---|---|---|
| `popularity.py` | Time-decayed weighted interaction score (view=1, click=1.5, wishlist=2.5, add_to_cart=4, purchase=8) + smoothed rating bonus | Works globally and per-category |
| `content_based.py` | Cosine similarity over 384-dim embeddings (`all-MiniLM-L6-v2` or explicit fallback vectorizer) built from title, description, category, brand, and attributes | Handles new products immediately |
| `item_similarity.py` | Item-to-item interaction co-occurrence similarity with configurable minimum support | Falls back to content similarity |
| `co_occurrence.py` | Purchase transaction association rules computing co-occurrence count, **support**, **confidence**, and **lift** | Falls back to item similarity / content similarity |
| `hybrid.py` | Multi-source candidate generation → min-max normalization → configurable weighted blend → duplicate & stock filtering → category diversification | Blends trending + category popular for new users |
| `explanations.py` | Signal-grounded explanations generated from actual dominant score contributors | Never fabricates signals |
| `evaluation.py` | Chronological train/test split evaluating `Precision@K`, `Recall@K`, `NDCG@K`, `MAP@K`, catalog coverage, diversity, and novelty | Reports `N/A` (`null`) when insufficient data |

## Hybrid Scoring Formula

```text
HybridScore(u, i) =
    W_content      * ContentSim(u, i)
  + W_popularity   * PopularityScore(i)
  + W_cooccurrence * CoOccurrenceScore(u, i)
  + W_recency      * RecencyScore(i)
```

Weights (`W_content`, `W_popularity`, `W_cooccurrence`, `W_recency`), `similarity_threshold`, `category_diversity`, `default_limit`, and `cache_ttl_seconds` are persisted in `recommendation_config` and editable live through the Admin Dashboard.

## Future Extension Adapters (Optional)

Under `backend/app/recommendation/adapters/`:
- `implicit_adapter.py` — Interface stub for Implicit ALS collaborative filtering.
- `lightfm_adapter.py` — Interface stub for LightFM hybrid matrix factorization.
- `xgboost_adapter.py` — Interface stub for XGBoost learning-to-rank reranker.

None of these are imported or required during MVP startup.
