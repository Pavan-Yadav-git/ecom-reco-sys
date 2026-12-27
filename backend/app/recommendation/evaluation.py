from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Set

import numpy as np
from sqlalchemy.orm import Session

from app.api.deps import get_or_create_reco_config
from app.models.analytics import UserEvent
from app.models.catalog import Product, ProductEmbedding
from app.recommendation.popularity import EVENT_WEIGHTS


def _precision_at_k(recs: Sequence[int], truth: Set[int], k: int) -> float:
    top = recs[:k]
    if not top:
        return 0.0
    return sum(1 for item in top if item in truth) / float(k)


def _recall_at_k(recs: Sequence[int], truth: Set[int], k: int) -> float:
    if not truth:
        return 0.0
    return sum(1 for item in recs[:k] if item in truth) / float(len(truth))


def _ndcg_at_k(recs: Sequence[int], truth: Set[int], k: int) -> float:
    if not truth:
        return 0.0
    dcg = 0.0
    for idx, item in enumerate(recs[:k]):
        if item in truth:
            dcg += 1.0 / math.log2(idx + 2)
    ideal_hits = min(len(truth), k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_hits))
    return (dcg / idcg) if idcg > 0 else 0.0


def _ap_at_k(recs: Sequence[int], truth: Set[int], k: int) -> float:
    if not truth:
        return 0.0
    hits = 0
    score = 0.0
    for idx, item in enumerate(recs[:k]):
        if item in truth:
            hits += 1
            score += hits / float(idx + 1)
    return score / float(min(len(truth), k))


def run_offline_evaluation(db: Session, k: int = 10, split_ratio: float = 0.75) -> Dict[str, Any]:
    """Chronological split evaluation comparing popularity, content-based, and hybrid.

    Prevents temporal leakage: only interactions before each user's split timestamp
    are used to generate recommendations evaluated against later held-out interactions.
    Returns `None` (N/A) for metrics whenever data is insufficient.
    """
    cfg = get_or_create_reco_config(db)
    products = db.query(Product).filter(Product.is_active.is_(True)).all()
    active_ids = [p.id for p in products]
    cat_map = {p.id: p.category_id for p in products}
    total_catalog = len(active_ids)

    events = (
        db.query(UserEvent)
        .filter(
            UserEvent.user_id.isnot(None),
            UserEvent.product_id.isnot(None),
            UserEvent.event_type.in_(list(EVENT_WEIGHTS.keys())),
        )
        .order_by(UserEvent.created_at.asc())
        .all()
    )

    if len(events) < 20 or total_catalog < 2:
        return {
            "k": k,
            "status": "insufficient_data",
            "message": "At least 20 user interaction events and 2 active products are required for chronological evaluation.",
            "evaluated_users": 0,
            "total_events": len(events),
            "catalog_size": total_catalog,
            "strategies": {},
        }

    # Global chronological cutoff
    split_idx = int(len(events) * split_ratio)
    train_events = events[:split_idx]
    test_events = events[split_idx:]

    user_train: Dict[int, List[tuple[int, float]]] = defaultdict(list)
    user_train_items: Dict[int, Set[int]] = defaultdict(set)
    train_item_pop: Dict[int, float] = defaultdict(float)
    train_item_count: Dict[int, int] = defaultdict(int)
    for ev in train_events:
        uid = int(ev.user_id)
        pid = int(ev.product_id)
        w = EVENT_WEIGHTS.get(ev.event_type, 1.0)
        user_train[uid].append((pid, w))
        user_train_items[uid].add(pid)
        train_item_pop[pid] += w
        train_item_count[pid] += 1

    user_test_truth: Dict[int, Set[int]] = defaultdict(set)
    for ev in test_events:
        uid = int(ev.user_id)
        pid = int(ev.product_id)
        if pid not in user_train_items[uid]:
            user_test_truth[uid].add(pid)

    eval_users = [uid for uid, truth in user_test_truth.items() if truth and uid in user_train]
    if not eval_users:
        return {
            "k": k,
            "status": "insufficient_data",
            "message": "No overlapping users with unseen held-out items in chronological test split.",
            "evaluated_users": 0,
            "total_events": len(events),
            "train_events": len(train_events),
            "test_events": len(test_events),
            "catalog_size": total_catalog,
            "strategies": {},
        }

    # Load embeddings matrix once
    emb_rows = (
        db.query(ProductEmbedding.product_id, ProductEmbedding.embedding)
        .filter(ProductEmbedding.product_id.in_(active_ids))
        .all()
    )
    emb_map: Dict[int, np.ndarray] = {}
    for pid, vec in emb_rows:
        arr = np.asarray(vec, dtype=np.float32)
        n = float(np.linalg.norm(arr))
        if n > 0:
            emb_map[int(pid)] = arr / n

    pop_ranked = [
        pid for pid, _ in sorted(train_item_pop.items(), key=lambda kv: kv[1], reverse=True)
    ]
    max_pop = max(train_item_pop.values(), default=1.0) or 1.0
    total_train_events = max(len(train_events), 1)

    strategy_recs: Dict[str, List[List[int]]] = {
        "popularity": [],
        "content_based": [],
        "hybrid": [],
    }
    truths: List[Set[int]] = []

    for uid in eval_users:
        truth = user_test_truth[uid]
        seen = user_train_items[uid]
        truths.append(truth)

        # 1. Popularity
        p_recs = [pid for pid in pop_ranked if pid not in seen][:k]
        strategy_recs["popularity"].append(p_recs)

        # 2. Content-based user profile vector
        content_scores: Dict[int, float] = {}
        acc: Optional[np.ndarray] = None
        for pid, w in user_train[uid]:
            vec = emb_map.get(pid)
            if vec is not None:
                acc = vec * w if acc is None else acc + vec * w
        if acc is not None:
            norm = float(np.linalg.norm(acc))
            if norm > 0:
                uvec = acc / norm
                for pid, ivec in emb_map.items():
                    if pid not in seen:
                        content_scores[pid] = float(max(0.0, ivec @ uvec))
        c_recs = [pid for pid, _ in sorted(content_scores.items(), key=lambda kv: kv[1], reverse=True)][:k]
        strategy_recs["content_based"].append(c_recs)

        # 3. Hybrid (content + popularity blend using configured weights)
        w_c = cfg.content_weight
        w_p = cfg.popularity_weight
        w_sum = (w_c + w_p) or 1.0
        h_scores: Dict[int, float] = {}
        for pid in active_ids:
            if pid in seen:
                continue
            sc_c = content_scores.get(pid, 0.0)
            sc_p = train_item_pop.get(pid, 0.0) / max_pop
            h_scores[pid] = (w_c / w_sum) * sc_c + (w_p / w_sum) * sc_p
        h_recs = [pid for pid, _ in sorted(h_scores.items(), key=lambda kv: kv[1], reverse=True)][:k]
        strategy_recs["hybrid"].append(h_recs)

    report_strategies: Dict[str, Dict[str, Optional[float]]] = {}
    for name, rec_lists in strategy_recs.items():
        if not rec_lists or all(len(r) == 0 for r in rec_lists):
            report_strategies[name] = {
                f"precision@{k}": None,
                f"recall@{k}": None,
                f"ndcg@{k}": None,
                f"map@{k}": None,
                "catalog_coverage": None,
                "category_diversity": None,
                "novelty": None,
            }
            continue
        p_sum = r_sum = n_sum = m_sum = div_sum = nov_sum = 0.0
        recommended_unique: Set[int] = set()
        for recs, truth in zip(rec_lists, truths):
            p_sum += _precision_at_k(recs, truth, k)
            r_sum += _recall_at_k(recs, truth, k)
            n_sum += _ndcg_at_k(recs, truth, k)
            m_sum += _ap_at_k(recs, truth, k)
            recommended_unique.update(recs)
            if recs:
                unique_cats = len({cat_map.get(pid) for pid in recs})
                div_sum += unique_cats / float(len(recs))
                nov = sum(
                    -math.log2(max(train_item_count.get(pid, 1), 1) / float(total_train_events))
                    for pid in recs
                ) / float(len(recs))
                nov_sum += nov

        n_u = float(len(eval_users))
        report_strategies[name] = {
            f"precision@{k}": round(p_sum / n_u, 4),
            f"recall@{k}": round(r_sum / n_u, 4),
            f"ndcg@{k}": round(n_sum / n_u, 4),
            f"map@{k}": round(m_sum / n_u, 4),
            "catalog_coverage": round(len(recommended_unique) / float(total_catalog), 4),
            "category_diversity": round(div_sum / n_u, 4),
            "novelty": round(nov_sum / n_u, 4),
        }

    return {
        "k": k,
        "status": "completed",
        "split_ratio": split_ratio,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "evaluated_users": len(eval_users),
        "train_events": len(train_events),
        "test_events": len(test_events),
        "catalog_size": total_catalog,
        "strategies": report_strategies,
    }
