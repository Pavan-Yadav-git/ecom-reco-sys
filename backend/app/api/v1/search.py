from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user, get_session_id
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import SearchResponseOut
from app.search.service import search_products

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=SearchResponseOut)
def search(
    q: str = Query(default="", max_length=250),
    mode: str = Query(default="hybrid", pattern="^(keyword|semantic|hybrid)$"),
    category: Optional[str] = None,
    brand: Optional[str] = None,
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    in_stock: bool = False,
    sort: str = Query(default="relevance"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=60),
    current_user: Optional[User] = Depends(get_optional_user),
    session_id: Optional[str] = Depends(get_session_id),
    db: Session = Depends(get_db),
):
    return search_products(
        db=db,
        query=q,
        mode=mode,
        category_slug=category,
        brand_slug=brand,
        min_price=min_price,
        max_price=max_price,
        min_rating=min_rating,
        in_stock_only=in_stock,
        sort_by=sort,
        page=page,
        page_size=page_size,
        user_id=current_user.id if current_user else None,
        session_id=session_id,
    )
