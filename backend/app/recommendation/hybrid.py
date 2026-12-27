from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_or_create_reco_config
from app.embeddings.service import embedding_service
from app.models.analytics import (
    RecommendationConfig,
    RecommendationImpression,
    RecommendationRequest,
)
from app.models.catalog import Product
from app.monitoring.metrics import record_recommendation
from app.recommendation.base import RecommendationCandidate
from app.recommendation.candidate_generator import generate_hybrid_signals
from app.recommendation.co_occurrence import FrequentlyBoughtTogetherRecommender
from app.recommendation.content_based import ContentBasedRecommender
from app.recommendation.item_similarity import ItemSimilarityRecommender
from app.recommendation.popularity import PopularityRecommender
from app.recommendation.ranking import rank_hybrid_candidates
from app.services.cache_service import cache_service

logger = logging.getLogger("ecom_reco_sys.recommendation")


def serialize_product_summary(p: Product) -> Dict[str, Any]:
    primary_img = None
    if p.images:
        primaries = [img for img in p.images if img.is_primary]
        primary_img = (primaries[0] if primaries else p.images[0]).image_url
    return {
        "id": p.id,
        "sku": p.sku,
        "slug": p.slug,
        "title": p.title,
        "price": float(p.price),
        "discount_percent": float(p.discount_percent),
        "final_price": float(p.final_price),
        "rating": float(p.rating),
        "review_count": int(p.review_count),
        "stock_quantity": int(p.stock_quantity),
        "in_stock": bool(p.in_stock),
        "category_id": p.category_id,
        "category_name": p.category.name if p.category else "",
        "category_slug": p.category.slug if p.category else "",
        "brand_id": p.brand_id,
        "brand_name": p.brand.name if p.brand else "",
        "primary_image": primary_img,
        "is_active": bool(p.is_active),
        "created_at": p.created_at.isoformat(),
    }


def _config_snapshot(cfg: RecommendationConfig) -> Dict[str, Any]:
    return {
        "content_weight": cfg.content_weight,
        "popularity_weight": cfg.popularity_weight,
        "cooccurrence_weight": cfg.cooccurrence_weight,
        "recency_weight": cfg.recency_weight,
        "similarity_threshold": cfg.similarity_threshold,
        "category_diversity": cfg.category_diversity,
        "default_limit": cfg.default_limit,
        "min_support_count": cfg.min_support_count,
        "cache_ttl_seconds": cfg.cache_ttl_seconds,
    }


class RecommendationService:
    def _hydrate_and_persist(
        self,
        db: Session,
        candidates: List[RecommendationCandidate],
        context: str,
        strategy: str,
        user_id: Optional[int],
        session_id: Optional[str],
        source_product_id: Optional[int],
        cfg: RecommendationConfig,
        is_cold_start: bool,
        latency_ms: float,
        cache_hit: bool,
    ) -> Dict[str, Any]:
        req_id = str(uuid.uuid4())
        pids = [c.product_id for c in candidates]
        products_by_id: Dict[int, Product] = {}
        if pids:
            prods = (
                db.query(Product)
                .options(
                    joinedload(Product.category),
                    joinedload(Product.brand),
                    joinedload(Product.images),
                )
                .filter(Product.id.in_(pids), Product.is_active.is_(True))
                .all()
            )
            products_by_id = {p.id: p for p in prods}

        items: List[Dict[str, Any]] = []
        impressions: List[RecommendationImpression] = []
        rank = 1
        seen: Set[int] = set()
        for cand in candidates:
            if cand.product_id in seen or cand.product_id not in products_by_id:
                continue
            seen.add(cand.product_id)
            items.append(
                {
                    "product": serialize_product_summary(products_by_id[cand.product_id]),
                    "score": round(float(cand.score), 4),
                    "rank": rank,
                    "strategy": cand.strategy,
                    "explanation": cand.explanation,
                    "score_breakdown": cand.score_breakdown,
                    "association_metrics": cand.association_metrics,
                }
            )
            impressions.append(
                RecommendationImpression(
                    request_id=req_id,
                    product_id=cand.product_id,
                    position=rank,
                    score=float(cand.score),
                    strategy=cand.strategy,
                    explanation=cand.explanation[:300],
                    score_breakdown=cand.score_breakdown,
                )
            )
            rank += 1

        try:
            req_row = RecommendationRequest(
                id=req_id,
                user_id=user_id,
                session_id=session_id,
                context=context,
                strategy=strategy,
                source_product_id=source_product_id,
                config_snapshot=_config_snapshot(cfg),
                item_count=len(items),
                latency_ms=round(latency_ms, 2),
                cache_hit=cache_hit,
            )
            db.add(req_row)
            db.flush()
            for imp in impressions:
                db.add(imp)
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.warning("Failed to persist recommendation impressions: %s", exc)

        return {
            "recommendation_id": req_id,
            "context": context,
            "strategy": strategy,
            "user_id": user_id,
            "source_product_id": source_product_id,
            "is_cold_start": is_cold_start,
            "cache_hit": cache_hit,
            "latency_ms": round(latency_ms, 2),
            "model_info": {
                "active_model": embedding_service.info["active_model"],
                "is_fallback": embedding_service.info["is_fallback"],
                "dimension": embedding_service.info["dimension"],
            },
            "items": items,
        }

    def get_personalized(
        self,
        db: Session,
        user_id: Optional[int],
        session_id: Optional[str] = None,
        limit: Optional[int] = None,
        context: str = "personalized",
        bypass_cache: bool = False,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        cfg = get_or_create_reco_config(db)
        k = limit or cfg.default_limit

        # Safe per-user / per-session cache key (never leaks across users!)
        cache_scope = f"u:{user_id}" if user_id is not None else f"s:{session_id}" if session_id else "anon"
        cache_key = f"reco:hybrid:{cache_scope}:{context}:{k}"
        if cache_scope != "anon":
            cached = cache_service.get_json(cache_key, bypass=bypass_cache)
            if cached is not None:
                latency_ms = (time.perf_counter() - t0) * 1000.0
                cands = [
                    RecommendationCandidate(
                        product_id=it["product"]["id"],
                        score=it["score"],
                        strategy=it["strategy"],
                        score_breakdown=it.get("score_breakdown", {}),
                        explanation=it["explanation"],
                    )
                    for it in cached["items"]
                ]
                res = self._hydrate_and_persist(
                    db, cands, context, cached["strategy"], user_id, session_id, None,
                    cfg, cached["is_cold_start"], latency_ms, cache_hit=True,
                )
                record_recommendation(cached["strategy"], latency_ms / 1000.0, True)
                return res

        try:
            signals = generate_hybrid_signals(
                db,
                user_id=user_id,
                session_id=session_id,
                similarity_threshold=cfg.similarity_threshold,
                min_support_count=cfg.min_support_count,
            )
            candidates = rank_hybrid_candidates(
                signals=signals,
                content_weight=cfg.content_weight,
                popularity_weight=cfg.popularity_weight,
                cooccurrence_weight=cfg.cooccurrence_weight,
                recency_weight=cfg.recency_weight,
                category_diversity=cfg.category_diversity,
                limit=k,
            )
            is_cold = bool(signals["is_cold_start"])
            strategy = "hybrid_cold_start" if is_cold else "hybrid"
            latency_ms = (time.perf_counter() - t0) * 1000.0
            res = self._hydrate_and_persist(
                db, candidates, context, strategy, user_id, session_id, None,
                cfg, is_cold, latency_ms, cache_hit=False,
            )
            if cache_scope != "anon":
                cache_service.set_json(cache_key, res, ttl_seconds=cfg.cache_ttl_seconds)
            record_recommendation(strategy, latency_ms / 1000.0, True)
            return res
        except Exception as exc:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            record_recommendation("hybrid", latency_ms / 1000.0, False)
            logger.exception("Hybrid recommendation error: %s", exc)
            raise

    def get_popularity(
        self,
        db: Session,
        mode: str = "popular",
        limit: Optional[int] = None,
        category_id: Optional[int] = None,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
        bypass_cache: bool = False,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        cfg = get_or_create_reco_config(db)
        k = limit or cfg.default_limit
        cache_key = f"reco:pop:{mode}:cat:{category_id or 'all'}:{k}"
        cached = cache_service.get_json(cache_key, bypass=bypass_cache)
        strategy = f"popularity_{mode}"
        if cached is not None:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            cands = [
                RecommendationCandidate(
                    product_id=it["product"]["id"],
                    score=it["score"],
                    strategy=it["strategy"],
                    score_breakdown=it.get("score_breakdown", {}),
                    explanation=it["explanation"],
                )
                for it in cached["items"]
            ]
            res = self._hydrate_and_persist(
                db, cands, mode, strategy, user_id, session_id, None,
                cfg, False, latency_ms, cache_hit=True,
            )
            record_recommendation(strategy, latency_ms / 1000.0, True)
            return res

        candidates = PopularityRecommender().recommend(
            db, limit=k, mode=mode, category_id=category_id
        )
        latency_ms = (time.perf_counter() - t0) * 1000.0
        res = self._hydrate_and_persist(
            db, candidates, mode, strategy, user_id, session_id, None,
            cfg, False, latency_ms, cache_hit=False,
        )
        cache_service.set_json(cache_key, res, ttl_seconds=cfg.cache_ttl_seconds)
        record_recommendation(strategy, latency_ms / 1000.0, True)
        return res

    def get_similar_products(
        self,
        db: Session,
        product_id: int,
        limit: Optional[int] = None,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        cfg = get_or_create_reco_config(db)
        k = limit or min(8, cfg.default_limit)
        candidates = ContentBasedRecommender().recommend(
            db, limit=k, product_id=product_id, threshold=max(0.05, cfg.similarity_threshold * 0.5)
        )
        strategy = candidates[0].strategy if candidates else "content_based"
        latency_ms = (time.perf_counter() - t0) * 1000.0
        res = self._hydrate_and_persist(
            db, candidates, "similar_products", strategy, user_id, session_id, product_id,
            cfg, len(candidates) == 0, latency_ms, cache_hit=False,
        )
        record_recommendation(strategy, latency_ms / 1000.0, True)
        return res

    def get_frequently_bought_together(
        self,
        db: Session,
        product_id: int,
        limit: int = 6,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        cfg = get_or_create_reco_config(db)
        candidates = FrequentlyBoughtTogetherRecommender(
            min_support_count=cfg.min_support_count
        ).recommend(db, limit=limit, product_id=product_id)
        strategy = candidates[0].strategy if candidates else "frequently_bought_together"
        latency_ms = (time.perf_counter() - t0) * 1000.0
        res = self._hydrate_and_persist(
            db, candidates, "frequently_bought_together", strategy, user_id, session_id,
            product_id, cfg, strategy != "frequently_bought_together", latency_ms, cache_hit=False,
        )
        record_recommendation(strategy, latency_ms / 1000.0, True)
        return res

    def get_customers_also_viewed(
        self,
        db: Session,
        product_id: int,
        limit: int = 6,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        cfg = get_or_create_reco_config(db)
        candidates = ItemSimilarityRecommender().recommend(
            db, limit=limit, product_id=product_id, min_support=cfg.min_support_count
        )
        strategy = "item_similarity"
        if not candidates:
            candidates = ContentBasedRecommender().recommend(
                db, limit=limit, product_id=product_id, threshold=0.05
            )
            for c in candidates:
                c.strategy = "also_viewed_content_fallback"
                c.explanation = "Recommended alternative with similar characteristics"
            strategy = "also_viewed_content_fallback"
        latency_ms = (time.perf_counter() - t0) * 1000.0
        res = self._hydrate_and_persist(
            db, candidates, "customers_also_viewed", strategy, user_id, session_id,
            product_id, cfg, strategy != "item_similarity", latency_ms, cache_hit=False,
        )
        record_recommendation(strategy, latency_ms / 1000.0, True)
        return res


recommendation_service = RecommendationService()
