from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional, Set

from app.recommendation.base import RecommendationCandidate
from app.recommendation.explanations import build_explanation


def _min_max_normalize(scores: Dict[int, float]) -> Dict[int, float]:
    if not scores:
        return {}
    vals = list(scores.values())
    hi = max(vals)
    lo = min(vals)
    if hi <= lo:
        return {k: (1.0 if hi > 0 else 0.0) for k in scores}
    span = hi - lo
    return {k: (v - lo) / span for k, v in scores.items()}


def rank_hybrid_candidates(
    signals: Dict[str, object],
    content_weight: float,
    popularity_weight: float,
    cooccurrence_weight: float,
    recency_weight: float,
    category_diversity: float,
    limit: int,
    exclude_ids: Optional[Set[int]] = None,
) -> List[RecommendationCandidate]:
    """Normalize, blend, filter duplicates/purchased items, and diversify categories."""
    is_cold_start = bool(signals["is_cold_start"])
    purchased_ids: Set[int] = signals["purchased_ids"]  # type: ignore[assignment]
    pref_slugs: Set[str] = signals["pref_category_slugs"]  # type: ignore[assignment]
    products_meta: Dict[int, Dict[str, object]] = signals["products_meta"]  # type: ignore[assignment]

    excluded = set(exclude_ids or ()) | purchased_ids

    n_content = _min_max_normalize(signals["content_map"])  # type: ignore[arg-type]
    n_pop = _min_max_normalize(signals["popularity_map"])  # type: ignore[arg-type]
    n_coocc = _min_max_normalize(signals["coocc_map"])  # type: ignore[arg-type]
    n_rec = _min_max_normalize(signals["recency_map"])  # type: ignore[arg-type]

    # Re-normalize effective weights when signals are missing (e.g. cold-start)
    w_c = content_weight if n_content else 0.0
    w_p = popularity_weight if n_pop else 0.0
    w_co = cooccurrence_weight if n_coocc else 0.0
    w_r = recency_weight if n_rec else 0.0
    w_sum = w_c + w_p + w_co + w_r
    if w_sum <= 0:
        w_p = 1.0
        w_sum = 1.0
    w_c, w_p, w_co, w_r = w_c / w_sum, w_p / w_sum, w_co / w_sum, w_r / w_sum

    candidate_ids = (set(n_content) | set(n_pop) | set(n_coocc) | set(n_rec)) - excluded
    scored: List[RecommendationCandidate] = []
    for pid in candidate_ids:
        meta = products_meta.get(pid)
        if meta is None:
            continue
        sc_c = n_content.get(pid, 0.0)
        sc_p = n_pop.get(pid, 0.0)
        sc_co = n_coocc.get(pid, 0.0)
        sc_r = n_rec.get(pid, 0.0)

        pref_match = str(meta["category_slug"]) in pref_slugs
        pref_boost = 0.08 if pref_match else 0.0
        final_score = min(1.0, (w_c * sc_c) + (w_p * sc_p) + (w_co * sc_co) + (w_r * sc_r) + pref_boost)

        breakdown = {
            "content_similarity": round(sc_c, 4),
            "popularity": round(sc_p, 4),
            "cooccurrence": round(sc_co, 4),
            "recency": round(sc_r, 4),
        }
        explanation = build_explanation(
            breakdown=breakdown,
            is_cold_start=is_cold_start,
            category_name=str(meta["category_name"]),
            matches_preference=pref_match,
        )
        scored.append(
            RecommendationCandidate(
                product_id=pid,
                score=round(final_score, 4),
                strategy="hybrid_cold_start" if is_cold_start else "hybrid",
                score_breakdown=breakdown,
                explanation=explanation,
            )
        )

    scored.sort(key=lambda c: c.score, reverse=True)

    # Category diversification (greedy re-ranking with configurable diversity factor)
    if category_diversity <= 0.0 or len(scored) <= 1:
        return scored[:limit]

    selected: List[RecommendationCandidate] = []
    remaining = list(scored)
    cat_counts: Dict[int, int] = defaultdict(int)
    max_per_cat = max(1, int(round(limit * (1.0 - 0.65 * category_diversity)))) if limit >= 4 else limit

    while remaining and len(selected) < limit:
        best_idx = 0
        best_adj = -1.0
        for idx, cand in enumerate(remaining):
            cat_id = int(products_meta[cand.product_id]["category_id"])
            count = cat_counts[cat_id]
            penalty = category_diversity * 0.18 * count
            if count >= max_per_cat and len(remaining) > (limit - len(selected)):
                penalty += 0.25
            adj = cand.score - penalty
            if adj > best_adj:
                best_adj = adj
                best_idx = idx
        chosen = remaining.pop(best_idx)
        cat_id = int(products_meta[chosen.product_id]["category_id"])
        cat_counts[cat_id] += 1
        selected.append(chosen)

    return selected
