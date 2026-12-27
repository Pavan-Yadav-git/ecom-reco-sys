from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.analytics import UserEvent
from app.models.catalog import Product
from app.models.user import User, UserPreference
from app.recommendation.hybrid import serialize_product_summary
from app.schemas.common import (
    ProductSummaryOut,
    UserOut,
    UserPreferenceOut,
    UserPreferenceUpdate,
    UserProfileUpdate,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
def get_profile(user: User = Depends(get_current_user)):
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name if user.role else "customer",
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.patch("/me", response_model=UserOut)
def update_profile(
    payload: UserProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.full_name = payload.full_name.strip()
    db.commit()
    db.refresh(user)
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name if user.role else "customer",
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.get("/me/preferences", response_model=UserPreferenceOut)
def get_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if pref is None:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


@router.put("/me/preferences", response_model=UserPreferenceOut)
def update_preferences(
    payload: UserPreferenceUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if pref is None:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
        db.flush()
    if payload.preferred_categories is not None:
        pref.preferred_categories = payload.preferred_categories
    if payload.preferred_brands is not None:
        pref.preferred_brands = payload.preferred_brands
    if payload.price_sensitivity is not None:
        pref.price_sensitivity = payload.price_sensitivity
    if payload.email_opt_in is not None:
        pref.email_opt_in = payload.email_opt_in
    db.commit()
    db.refresh(pref)
    return pref


@router.get("/me/recently-viewed", response_model=List[ProductSummaryOut])
def recently_viewed(
    limit: int = 8,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    events = (
        db.query(UserEvent.product_id)
        .filter(
            UserEvent.user_id == user.id,
            UserEvent.event_type == "product_view",
            UserEvent.product_id.isnot(None),
        )
        .order_by(UserEvent.created_at.desc())
        .limit(60)
        .all()
    )
    ordered_ids: List[int] = []
    seen = set()
    for (pid,) in events:
        if pid is not None and pid not in seen:
            seen.add(int(pid))
            ordered_ids.append(int(pid))
        if len(ordered_ids) >= min(limit, 24):
            break
    if not ordered_ids:
        return []
    prods = (
        db.query(Product)
        .options(
            joinedload(Product.category),
            joinedload(Product.brand),
            joinedload(Product.images),
        )
        .filter(Product.id.in_(ordered_ids), Product.is_active.is_(True))
        .all()
    )
    by_id = {p.id: p for p in prods}
    return [serialize_product_summary(by_id[pid]) for pid in ordered_ids if pid in by_id]
