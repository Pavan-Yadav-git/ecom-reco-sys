from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.analytics import (
    RecommendationClick,
    RecommendationImpression,
    UserEvent,
)
from app.schemas.common import VALID_EVENT_TYPES

logger = logging.getLogger("ecom_reco_sys.events")


def record_event(
    db: Session,
    event_type: str,
    product_id: Optional[int] = None,
    user_id: Optional[int] = None,
    session_id: Optional[str] = None,
    recommendation_request_id: Optional[str] = None,
    event_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Persist user event with idempotency and strict recommendation click attribution.

    A `recommendation_click` is ONLY counted in `recommendation_clicks` when a
    matching `recommendation_impressions` row exists for `(request_id, product_id)`.
    """
    if event_type not in VALID_EVENT_TYPES:
        raise AppError(f"Unsupported event_type: {event_type}", code="INVALID_EVENT_TYPE")

    eid = event_id or str(uuid.uuid4())
    existing = db.query(UserEvent).filter(UserEvent.event_id == eid).first()
    if existing is not None:
        return {
            "id": existing.id,
            "event_id": existing.event_id,
            "event_type": existing.event_type,
            "attributed_click": False,
            "deduplicated": True,
        }

    ev = UserEvent(
        event_id=eid,
        user_id=user_id,
        session_id=session_id,
        event_type=event_type,
        product_id=product_id,
        recommendation_request_id=recommendation_request_id,
        metadata_json=metadata or {},
    )
    db.add(ev)

    attributed_click = False
    if event_type == "recommendation_click" and recommendation_request_id and product_id is not None:
        impression = (
            db.query(RecommendationImpression)
            .filter(
                RecommendationImpression.request_id == recommendation_request_id,
                RecommendationImpression.product_id == product_id,
            )
            .first()
        )
        if impression is not None:
            session_key = f"u:{user_id}" if user_id is not None else f"s:{session_id or 'anon'}"
            dup_click = (
                db.query(RecommendationClick)
                .filter(
                    RecommendationClick.request_id == recommendation_request_id,
                    RecommendationClick.product_id == product_id,
                    RecommendationClick.session_key == session_key,
                )
                .first()
            )
            if dup_click is None:
                db.add(
                    RecommendationClick(
                        request_id=recommendation_request_id,
                        product_id=product_id,
                        user_id=user_id,
                        session_key=session_key,
                        position=impression.position,
                    )
                )
                attributed_click = True
        else:
            logger.info(
                "Ignored unattributed recommendation_click (req=%s, product=%s)",
                recommendation_request_id,
                product_id,
            )

    db.commit()
    db.refresh(ev)
    return {
        "id": ev.id,
        "event_id": ev.event_id,
        "event_type": ev.event_type,
        "attributed_click": attributed_click,
        "deduplicated": False,
    }
