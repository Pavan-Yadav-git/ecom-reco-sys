from __future__ import annotations

import jwt
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.commerce import Cart, Wishlist
from app.models.user import Role, User, UserPreference
from app.schemas.common import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name if user.role else "customer",
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _issue_tokens(user: User) -> TokenResponse:
    role_name = user.role.name if user.role else "customer"
    return TokenResponse(
        access_token=create_access_token(user.id, role_name, user.email),
        refresh_token=create_refresh_token(user.id, role_name),
        expires_in=settings.access_token_expire_minutes * 60,
        user=_user_out(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing is not None:
        raise ConflictError("An account with this email already exists")

    customer_role = db.query(Role).filter(Role.name == "customer").first()
    if customer_role is None:
        customer_role = Role(name="customer", description="Standard storefront customer")
        db.add(customer_role)
        db.flush()

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=customer_role.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(UserPreference(user_id=user.id))
    db.add(Cart(user_id=user.id))
    db.add(Wishlist(user_id=user.id))
    db.commit()

    user = db.query(User).options(joinedload(User.role)).filter(User.id == user.id).first()
    return _issue_tokens(user)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.email == email)
        .first()
    )
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password")
    return _issue_tokens(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
        user_id = int(decoded["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise UnauthorizedError("Invalid or expired refresh token")

    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == user_id, User.is_active.is_(True))
        .first()
    )
    if user is None:
        raise UnauthorizedError("Account not found or inactive")
    return _issue_tokens(user)


@router.post("/logout")
def logout():
    # Stateless JWT logout; clients clear stored tokens.
    return {"status": "ok", "message": "Signed out successfully"}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return _user_out(current_user)
