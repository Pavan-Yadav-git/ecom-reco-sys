from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user, get_session_id
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import EventCreate, EventOut
from app.services.event_service import record_event

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def track_event(
    payload: EventCreate,
    current_user: Optional[User] = Depends(get_optional_user),
    header_session_id: Optional[str] = Depends(get_session_id),
    db: Session = Depends(get_db),
):
    return record_event(
        db=db,
        event_type=payload.event_type,
        product_id=payload.product_id,
        user_id=current_user.id if current_user else None,
        session_id=payload.session_id or header_session_id,
        recommendation_request_id=payload.recommendation_request_id,
        event_id=payload.event_id,
        metadata=payload.metadata,
    )
