from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from sqlalchemy.orm import Session

from app.db.base import HAS_PGVECTOR
from app.models.catalog import Product, ProductEmbedding
from app.recommendation.base import BaseRecommender, RecommendationCandidate


def _is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql" and HAS_PGVECTOR


def _load_active_embeddings(
    db: Session,
) -> Tuple[List[int], np.ndarray]:
    """Load embeddings for active in-stock products as normalized float32 matrix (SQLite path)."""
    rows = (
        db.query(ProductEmbedding.product_id, ProductEmbedding.embedding)
        .join(Product, Product.id == ProductEmbedding.product_id)
        .filter(Product.is_active.is_(True), Product.stock_quantity > 0)
        .all()
    )
    if not rows:
        return [], np.zeros((0, 0), dtype=np.float32)

    ids = [int(r[0]) for r in rows]
    mat = np.asarray([r[1] for r in rows], dtype=np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    mat = mat / norms
    return ids, mat


def cosine_similarities_to_vector(
    db: Session,
    query_vector: np.ndarray,
    exclude_ids: Optional[set[int]] = None,
    threshold: float = 0.0,
    top_k: Optional[int] = None,
) -> Dict[int, float]:
    """Compute cosine similarity against active product embeddings.

    Uses native pgvector SQL cosine distance on PostgreSQL to keep RAM flat on Render Free,
    and falls back to vectorized NumPy on SQLite.
    """
    q = np.asarray(query_vector, dtype=np.float32)
    q_norm = float(np.linalg.norm(q))
    if q_norm == 0.0:
        return {}
    q = q / q_norm
    excluded = exclude_ids or set()

    if _is_postgres(db):
        distance_expr = ProductEmbedding.embedding.cosine_distance(q.tolist())
        sql_q = (
            db.query(ProductEmbedding.product_id, distance_expr.label("distance"))
            .join(Product, Product.id == ProductEmbedding.product_id)
            .filter(Product.is_active.is_(True), Product.stock_quantity > 0)
        )
        if excluded:
            sql_q = sql_q.filter(ProductEmbedding.product_id.notin_(list(excluded)))
        sql_q = sql_q.order_by(distance_expr.asc())
        if top_k is not None:
            sql_q = sql_q.limit(top_k)

        out: Dict[int, float] = {}
        for pid, dist in sql_q.all():
            sim = float(max(0.0, min(1.0, 1.0 - float(dist))))
            if sim >= threshold:
                out[int(pid)] = sim
        return out

    ids, mat = _load_active_embeddings(db)
    if not ids or mat.size == 0 or q.shape[0] != mat.shape[1]:
        return {}
    sims = mat @ q
    out = {}
    for pid, s in zip(ids, sims.tolist()):
        if pid in excluded:
            continue
        if s >= threshold:
            out[pid] = float(max(0.0, min(1.0, s)))
    if top_k is not None and len(out) > top_k:
        out = dict(sorted(out.items(), key=lambda kv: kv[1], reverse=True)[:top_k])
    return out


def build_user_profile_vector(
    db: Session,
    product_weights: Sequence[Tuple[int, float]],
) -> Optional[np.ndarray]:
    """Weighted average of stored embeddings of products the user recently interacted with."""
    if not product_weights:
        return None
    pids = [pid for pid, _ in product_weights]
    rows = (
        db.query(ProductEmbedding.product_id, ProductEmbedding.embedding)
        .filter(ProductEmbedding.product_id.in_(pids))
        .all()
    )
    if not rows:
        return None
    emb_map = {int(pid): np.asarray(vec, dtype=np.float32) for pid, vec in rows}
    acc: Optional[np.ndarray] = None
    total_w = 0.0
    for pid, w in product_weights:
        vec = emb_map.get(pid)
        if vec is None or w <= 0:
            continue
        acc = vec * w if acc is None else acc + vec * w
        total_w += w
    if acc is None or total_w <= 0:
        return None
    norm = float(np.linalg.norm(acc))
    return (acc / norm) if norm > 0 else None


class ContentBasedRecommender(BaseRecommender):
    name = "content_based"

    def recommend(
        self,
        db: Session,
        limit: int = 12,
        user_id: Optional[int] = None,
        product_id: Optional[int] = None,
        exclude_ids: Optional[set[int]] = None,
        threshold: float = 0.1,
    ) -> List[RecommendationCandidate]:
        if product_id is None:
            return []
        excluded = set(exclude_ids or ())
        excluded.add(product_id)

        source_emb = (
            db.query(ProductEmbedding)
            .filter(ProductEmbedding.product_id == product_id)
            .first()
        )
        if source_emb is None:
            src_prod = db.query(Product).filter(Product.id == product_id).first()
            if src_prod is None:
                return []
            peers = (
                db.query(Product)
                .filter(
                    Product.category_id == src_prod.category_id,
                    Product.id.notin_(excluded),
                    Product.is_active.is_(True),
                    Product.stock_quantity > 0,
                )
                .order_by(Product.rating.desc(), Product.review_count.desc())
                .limit(limit)
                .all()
            )
            return [
                RecommendationCandidate(
                    product_id=p.id,
                    score=round(max(0.1, p.rating / 5.0), 4),
                    strategy="content_category_fallback",
                    score_breakdown={"category_match": 1.0},
                    explanation=f"Similar item in the same category ({src_prod.category.name if src_prod.category else 'Catalog'})",
                )
                for p in peers
            ]

        sims = cosine_similarities_to_vector(
            db,
            np.asarray(source_emb.embedding, dtype=np.float32),
            exclude_ids=excluded,
            threshold=threshold,
            top_k=limit,
        )
        ranked = sorted(sims.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        return [
            RecommendationCandidate(
                product_id=pid,
                score=round(sim, 4),
                strategy="content_based",
                score_breakdown={"content_similarity": round(sim, 4)},
                explanation="Similar attributes, description, and category profile",
            )
            for pid, sim in ranked
        ]
