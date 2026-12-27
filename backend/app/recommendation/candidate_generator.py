from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.models.analytics import UserEvent
from app.models.catalog import Product
from app.models.user import UserPreference
from app.recommendation.content_based import (
    build_user_profile_vector,
    cosine_similarities_to_vector,
)
from app.recommendation.item_similarity import compute_item_cooccurrence
from app.recommendation.popularity import EVENT_WEIGHTS, compute_popularity_scores


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def get_user_interaction_profile(
    db: Session,
    user_id: Optional[int],
    session_id: Optional[str] = None,
    max_events: int = 80,
) -> Tuple[List[Tuple[int, float]], Set[int], Set[int]]:
    """Return (weighted_product_list, interacted_ids, purchased_ids)."""
    if user_id is None and not session_id:
        return [], set(), set()

    q = db.query(UserEvent).filter(
        UserEvent.product_id.isnot(None),
        UserEvent.event_type.in_(list(EVENT_WEIGHTS.keys())),
    )
    if user_id is not None:
        q = q.filter(UserEvent.user_id == user_id)
    else:
        q = q.filter(UserEvent.session_id == session_id)

    events = q.order_by(UserEvent.created_at.desc()).limit(max_events).all()
    if not events:
        return [], set(), set()

    now = datetime.now(timezone.utc)
    weights: Dict[int, float] = {}
    interacted: Set[int] = set()
    purchased: Set[int] = set()

    for ev in events:
        pid = int(ev.product_id)
        age_days = max((now - _to_utc(ev.created_at)).total_seconds() / 86400.0, 0.0)
        decay = math.exp(-age_days / 21.0)
        w = EVENT_WEIGHTS.get(ev.event_type, 1.0) * decay
        weights[pid] = weights.get(pid, 0.0) + w
        interacted.add(pid)
        if ev.event_type == "purchase":
            purchased.add(pid)

    weighted_list = sorted(weights.items(), key=lambda kv: kv[1], reverse=True)
    return weighted_list, interacted, purchased


def generate_hybrid_signals(
    db: Session,
    user_id: Optional[int],
    session_id: Optional[str],
    similarity_threshold: float,
    min_support_count: int,
) -> Dict[str, object]:
    """Gather normalized multi-strategy signal maps for hybrid ranking."""
    weighted_history, interacted, purchased = get_user_interaction_profile(
        db, user_id=user_id, session_id=session_id
    )
    is_cold_start = len(weighted_history) == 0

    pop_data = compute_popularity_scores(db, half_life_days=14.0)
    popularity_map = {pid: d["popularity"] for pid, d in pop_data.items()}
    recency_map = {pid: d["recency"] for pid, d in pop_data.items()}

    content_map: Dict[int, float] = {}
    coocc_map: Dict[int, float] = {}

    if not is_cold_start:
        profile_vec = build_user_profile_vector(db, weighted_history[:25])
        if profile_vec is not None:
            content_map = cosine_similarities_to_vector(
                db,
                profile_vec,
                exclude_ids=purchased,
                threshold=similarity_threshold,
            )
        seed_ids = {pid for pid, _ in weighted_history[:12]}
        coocc_map = compute_item_cooccurrence(db, seed_ids, min_support=min_support_count)

    # Boost preferred categories from explicit user preferences when available
    pref_category_slugs: Set[str] = set()
    if user_id is not None:
        pref = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
        if pref and pref.preferred_categories:
            pref_category_slugs = {str(s).lower() for s in pref.preferred_categories}

    products_meta = {
        p.id: {
            "category_id": p.category_id,
            "category_slug": p.category.slug.lower() if p.category else "",
            "category_name": p.category.name if p.category else "",
            "title": p.title,
        }
        for p in db.query(Product)
        .filter(Product.is_active.is_(True), Product.stock_quantity > 0)
        .all()
    }

    return {
        "is_cold_start": is_cold_start,
        "interacted_ids": interacted,
        "purchased_ids": purchased,
        "weighted_history": weighted_history,
        "popularity_map": popularity_map,
        "recency_map": recency_map,
        "content_map": content_map,
        "coocc_map": coocc_map,
        "pref_category_slugs": pref_category_slugs,
        "products_meta": products_meta,
    }
