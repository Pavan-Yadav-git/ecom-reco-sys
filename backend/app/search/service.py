from __future__ import annotations

import logging
import math
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_or_create_reco_config
from app.embeddings.service import embedding_service
from app.models.analytics import SearchLog
from app.models.catalog import Brand, Category, Product
from app.monitoring.metrics import record_search
from app.recommendation.content_based import cosine_similarities_to_vector
from app.recommendation.hybrid import serialize_product_summary

logger = logging.getLogger("ecom_reco_sys.search")

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _keyword_score(product: Product, query_lower: str, tokens: List[str]) -> float:
    title = product.title.lower()
    desc = product.description.lower()
    cat = product.category.name.lower() if product.category else ""
    brand = product.brand.name.lower() if product.brand else ""
    tags = " ".join(str(t).lower() for t in (product.tags or []))
    sku = product.sku.lower()

    score = 0.0
    if query_lower == title or query_lower == sku:
        score += 1.0
    elif query_lower in title:
        score += 0.72
    if query_lower in cat or query_lower in brand:
        score += 0.35
    if query_lower in tags:
        score += 0.35
    if query_lower in desc:
        score += 0.25

    if tokens:
        matched = 0.0
        for tok in tokens:
            if tok in title:
                matched += 1.0
            elif tok in tags or tok in brand or tok in cat:
                matched += 0.75
            elif tok in desc:
                matched += 0.4
        score += 0.55 * (matched / float(len(tokens)))

    return min(1.0, score)


def search_products(
    db: Session,
    query: str,
    mode: str = "hybrid",
    category_slug: Optional[str] = None,
    brand_slug: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    min_rating: Optional[float] = None,
    in_stock_only: bool = False,
    sort_by: str = "relevance",
    page: int = 1,
    page_size: int = 12,
    user_id: Optional[int] = None,
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    cfg = get_or_create_reco_config(db)
    q_clean = query.strip()
    q_lower = q_clean.lower()
    tokens = _TOKEN_RE.findall(q_lower)
    mode_norm = mode.lower() if mode.lower() in ("keyword", "semantic", "hybrid") else "hybrid"

    sql_q = (
        db.query(Product)
        .options(
            joinedload(Product.category),
            joinedload(Product.brand),
            joinedload(Product.images),
        )
        .filter(Product.is_active.is_(True))
    )
    if category_slug:
        sql_q = sql_q.join(Category, Product.category_id == Category.id).filter(
            Category.slug == category_slug
        )
    if brand_slug:
        sql_q = sql_q.join(Brand, Product.brand_id == Brand.id).filter(Brand.slug == brand_slug)
    if min_price is not None:
        sql_q = sql_q.filter(Product.price >= min_price)
    if max_price is not None:
        sql_q = sql_q.filter(Product.price <= max_price)
    if min_rating is not None:
        sql_q = sql_q.filter(Product.rating >= min_rating)
    if in_stock_only:
        sql_q = sql_q.filter(Product.stock_quantity > 0)

    candidates = sql_q.all()

    semantic_scores: Dict[int, float] = {}
    emb_is_fallback = embedding_service.info["is_fallback"]
    fallback_reason: Optional[str] = None
    if q_clean and mode_norm in ("semantic", "hybrid"):
        compatible, reason = embedding_service.is_query_compatible_with_stored(db)
        emb_is_fallback = embedding_service.info["is_fallback"]
        if compatible:
            q_vec = embedding_service.encode_query(q_clean)
            if q_vec is not None:
                semantic_scores = cosine_similarities_to_vector(db, q_vec, threshold=0.01)
            else:
                fallback_reason = "query_encoding_unavailable"
                if mode_norm == "semantic":
                    mode_norm = "keyword"
        else:
            fallback_reason = reason
            if mode_norm == "semantic":
                mode_norm = "keyword"

    w_kw = cfg.keyword_search_weight if mode_norm != "semantic" else 0.0
    w_sem = cfg.semantic_search_weight if mode_norm != "keyword" and semantic_scores else 0.0
    if mode_norm == "keyword":
        w_kw, w_sem = 1.0, 0.0
    elif mode_norm == "semantic" and semantic_scores:
        w_kw, w_sem = 0.0, 1.0
    w_sum = (w_kw + w_sem) or 1.0
    w_kw /= w_sum
    w_sem /= w_sum

    scored_items: List[Tuple[Product, float, float, float, str]] = []
    for prod in candidates:
        if not q_clean:
            scored_items.append((prod, 1.0, 0.0, 0.0, "catalog_browse"))
            continue
        kw_s = _keyword_score(prod, q_lower, tokens) if mode_norm in ("keyword", "hybrid") else 0.0
        sem_s = semantic_scores.get(prod.id, 0.0) if mode_norm in ("semantic", "hybrid") else 0.0
        rel = (w_kw * kw_s) + (w_sem * sem_s)

        if mode_norm == "keyword" and kw_s <= 0.0:
            continue
        if mode_norm == "semantic" and sem_s < 0.08:
            continue
        if mode_norm == "hybrid" and kw_s <= 0.0 and sem_s < 0.14:
            continue

        reason = (
            "keyword+semantic"
            if kw_s > 0.1 and sem_s > 0.12
            else "keyword_match"
            if kw_s >= sem_s
            else "semantic_match"
        )
        scored_items.append((prod, rel, kw_s, sem_s, reason))

    if sort_by == "price_asc":
        scored_items.sort(key=lambda x: x[0].final_price)
    elif sort_by == "price_desc":
        scored_items.sort(key=lambda x: x[0].final_price, reverse=True)
    elif sort_by == "rating":
        scored_items.sort(key=lambda x: (x[0].rating, x[0].review_count), reverse=True)
    elif sort_by == "newest":
        scored_items.sort(key=lambda x: x[0].created_at, reverse=True)
    else:
        scored_items.sort(key=lambda x: (x[1], x[0].rating), reverse=True)

    total = len(scored_items)
    total_pages = max(1, math.ceil(total / float(page_size))) if total > 0 else 1
    page_clamped = max(1, min(page, total_pages))
    start = (page_clamped - 1) * page_size
    slice_items = scored_items[start : start + page_size]

    # Simple deterministic query suggestions from matching product titles/categories
    suggestions: List[str] = []
    if q_clean:
        seen_s = set()
        for prod, _, _, _, _ in scored_items[:6]:
            for cand in (prod.title, prod.category.name if prod.category else ""):
                low = cand.lower()
                if cand and low != q_lower and low not in seen_s:
                    seen_s.add(low)
                    suggestions.append(cand)
            if len(suggestions) >= 5:
                break

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    record_search(mode_norm)

    if q_clean:
        try:
            db.add(
                SearchLog(
                    query=q_clean[:300],
                    mode=mode_norm,
                    user_id=user_id,
                    session_id=session_id,
                    results_count=total,
                    latency_ms=latency_ms,
                    filters_json={
                        "category": category_slug,
                        "brand": brand_slug,
                        "min_price": min_price,
                        "max_price": max_price,
                        "min_rating": min_rating,
                        "in_stock_only": in_stock_only,
                    },
                )
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.debug("Failed to persist search log: %s", exc)

    return {
        "query": q_clean,
        "mode": mode_norm,
        "total": total,
        "page": page_clamped,
        "page_size": page_size,
        "total_pages": total_pages,
        "latency_ms": latency_ms,
        "embedding_is_fallback": emb_is_fallback,
        "fallback_reason": fallback_reason,
        "items": [
            {
                "product": serialize_product_summary(prod),
                "relevance_score": round(rel, 4),
                "keyword_score": round(kw_s, 4),
                "semantic_score": round(sem_s, 4),
                "match_reason": reason,
            }
            for prod, rel, kw_s, sem_s, reason in slice_items
        ],
        "suggestions": suggestions[:5],
    }
