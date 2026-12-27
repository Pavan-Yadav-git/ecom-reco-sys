from __future__ import annotations

from typing import Optional

import jwt
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.db.session import get_db
from app.models.analytics import RecommendationConfig
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def _resolve_user(token: str, db: Session) -> User:
    try:
        payload = decode_token(token, expected_type="access")
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise UnauthorizedError("Invalid or expired authentication token")

    user = db.query(User).options(joinedload(User.role)).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise UnauthorizedError("User account not found or inactive")
    return user


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Authentication token is required")
    return _resolve_user(credentials.credentials, db)


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if credentials is None or not credentials.credentials:
        return None
    try:
        return _resolve_user(credentials.credentials, db)
    except UnauthorizedError:
        return None


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role is None or user.role.name.lower() != "admin":
        raise ForbiddenError("Administrator access required")
    return user


def get_session_id(x_session_id: Optional[str] = Header(default=None)) -> Optional[str]:
    if not x_session_id:
        return None
    return x_session_id.strip()[:120]


def get_or_create_reco_config(db: Session) -> RecommendationConfig:
    cfg = db.query(RecommendationConfig).filter(RecommendationConfig.id == 1).first()
    if cfg is None:
        cfg = RecommendationConfig(
            id=1,
            content_weight=settings.reco_content_weight,
            popularity_weight=settings.reco_popularity_weight,
            cooccurrence_weight=settings.reco_cooccurrence_weight,
            recency_weight=settings.reco_recency_weight,
            default_limit=settings.reco_default_limit,
            similarity_threshold=settings.reco_similarity_threshold,
            category_diversity=settings.reco_category_diversity,
            cache_ttl_seconds=settings.cache_ttl_seconds,
            keyword_search_weight=settings.search_keyword_weight,
            semantic_search_weight=settings.search_semantic_weight,
            min_support_count=2,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg
