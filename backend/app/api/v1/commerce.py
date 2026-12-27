from __future__ import annotations

import uuid
from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.errors import AppError, NotFoundError
from app.db.session import get_db
from app.models.catalog import Product
from app.models.commerce import (
    Cart,
    CartItem,
    Order,
    OrderItem,
    Wishlist,
    WishlistItem,
)
from app.models.user import User
from app.recommendation.hybrid import serialize_product_summary
from app.schemas.common import (
    CartItemAdd,
    CartItemOut,
    CartItemUpdate,
    CartOut,
    CheckoutRequest,
    OrderItemOut,
    OrderOut,
    WishlistItemOut,
)
from app.services.cache_service import cache_service
from app.services.event_service import record_event

router = APIRouter(tags=["commerce"])


def _get_or_create_cart(db: Session, user_id: int) -> Cart:
    cart = db.query(Cart).filter(Cart.user_id == user_id).first()
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def _get_or_create_wishlist(db: Session, user_id: int) -> Wishlist:
    wl = db.query(Wishlist).filter(Wishlist.user_id == user_id).first()
    if wl is None:
        wl = Wishlist(user_id=user_id)
        db.add(wl)
        db.commit()
        db.refresh(wl)
    return wl


def _serialize_cart(db: Session, user_id: int) -> CartOut:
    cart = _get_or_create_cart(db, user_id)
    rows = (
        db.query(CartItem)
        .options(
            joinedload(CartItem.product).joinedload(Product.category),
            joinedload(CartItem.product).joinedload(Product.brand),
            joinedload(CartItem.product).joinedload(Product.images),
        )
        .filter(CartItem.cart_id == cart.id)
        .order_by(CartItem.added_at.desc())
        .all()
    )
    items: List[CartItemOut] = []
    subtotal = 0.0
    total = 0.0
    count = 0
    for row in rows:
        prod = row.product
        if prod is None:
            continue
        unit_p = float(prod.price)
        final_u = float(prod.final_price)
        line_raw = unit_p * row.quantity
        line_final = round(final_u * row.quantity, 2)
        subtotal += line_raw
        total += line_final
        count += row.quantity
        items.append(
            CartItemOut(
                id=row.id,
                product_id=prod.id,
                quantity=row.quantity,
                unit_price=unit_p,
                discount_percent=float(prod.discount_percent),
                final_unit_price=final_u,
                line_total=line_final,
                product=serialize_product_summary(prod),
            )
        )
    subtotal = round(subtotal, 2)
    total = round(total, 2)
    return CartOut(
        items=items,
        item_count=count,
        subtotal=subtotal,
        discount_total=round(max(0.0, subtotal - total), 2),
        total_amount=total,
    )


@router.get("/cart", response_model=CartOut)
def get_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_cart(db, user.id)


@router.post("/cart/items", response_model=CartOut, status_code=status.HTTP_201_CREATED)
def add_to_cart(
    payload: CartItemAdd,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prod = (
        db.query(Product)
        .filter(Product.id == payload.product_id, Product.is_active.is_(True))
        .first()
    )
    if prod is None:
        raise NotFoundError("Product not found")
    if prod.stock_quantity < payload.quantity:
        raise AppError("Insufficient stock for requested quantity", code="OUT_OF_STOCK")

    cart = _get_or_create_cart(db, user.id)
    item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.product_id == prod.id)
        .first()
    )
    if item is None:
        item = CartItem(cart_id=cart.id, product_id=prod.id, quantity=payload.quantity)
        db.add(item)
    else:
        item.quantity = min(50, item.quantity + payload.quantity)
    db.commit()

    record_event(
        db,
        event_type="add_to_cart",
        product_id=prod.id,
        user_id=user.id,
        metadata={"quantity": payload.quantity},
    )
    cache_service.invalidate_recommendations()
    return _serialize_cart(db, user.id)


@router.patch("/cart/items/{product_id}", response_model=CartOut)
def update_cart_item(
    product_id: int,
    payload: CartItemUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, user.id)
    item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.product_id == product_id)
        .first()
    )
    if item is None:
        raise NotFoundError("Item not found in cart")
    item.quantity = payload.quantity
    db.commit()
    return _serialize_cart(db, user.id)


@router.delete("/cart/items/{product_id}", response_model=CartOut)
def remove_cart_item(
    product_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, user.id)
    item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.product_id == product_id)
        .first()
    )
    if item is not None:
        db.delete(item)
        db.commit()
        record_event(db, event_type="remove_from_cart", product_id=product_id, user_id=user.id)
    return _serialize_cart(db, user.id)


@router.get("/wishlist", response_model=List[WishlistItemOut])
def get_wishlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wl = _get_or_create_wishlist(db, user.id)
    rows = (
        db.query(WishlistItem)
        .options(
            joinedload(WishlistItem.product).joinedload(Product.category),
            joinedload(WishlistItem.product).joinedload(Product.brand),
            joinedload(WishlistItem.product).joinedload(Product.images),
        )
        .filter(WishlistItem.wishlist_id == wl.id)
        .order_by(WishlistItem.added_at.desc())
        .all()
    )
    return [
        WishlistItemOut(
            id=row.id,
            product_id=row.product_id,
            added_at=row.added_at,
            product=serialize_product_summary(row.product),
        )
        for row in rows
        if row.product is not None
    ]


@router.post("/wishlist/{product_id}", status_code=status.HTTP_201_CREATED)
def add_to_wishlist(
    product_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id, Product.is_active.is_(True)).first()
    if prod is None:
        raise NotFoundError("Product not found")
    wl = _get_or_create_wishlist(db, user.id)
    exists = (
        db.query(WishlistItem)
        .filter(WishlistItem.wishlist_id == wl.id, WishlistItem.product_id == product_id)
        .first()
    )
    if exists is None:
        db.add(WishlistItem(wishlist_id=wl.id, product_id=product_id))
        db.commit()
        record_event(db, event_type="add_to_wishlist", product_id=product_id, user_id=user.id)
    return {"status": "ok", "product_id": product_id}


@router.delete("/wishlist/{product_id}")
def remove_from_wishlist(
    product_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = _get_or_create_wishlist(db, user.id)
    row = (
        db.query(WishlistItem)
        .filter(WishlistItem.wishlist_id == wl.id, WishlistItem.product_id == product_id)
        .first()
    )
    if row is not None:
        db.delete(row)
        db.commit()
        record_event(db, event_type="remove_from_wishlist", product_id=product_id, user_id=user.id)
    return {"status": "ok", "product_id": product_id}


def _serialize_order(order: Order) -> OrderOut:
    items_out: List[OrderItemOut] = []
    for it in order.items:
        prod = it.product
        primary_img = None
        if prod and prod.images:
            prim = [img for img in prod.images if img.is_primary]
            primary_img = (prim[0] if prim else prod.images[0]).image_url
        items_out.append(
            OrderItemOut(
                id=it.id,
                product_id=it.product_id,
                product_title=prod.title if prod else f"Product #{it.product_id}",
                product_slug=prod.slug if prod else "",
                primary_image=primary_img,
                quantity=it.quantity,
                unit_price=float(it.unit_price),
                discount_percent=float(it.discount_percent),
                line_total=float(it.line_total),
            )
        )
    return OrderOut(
        id=order.id,
        order_number=order.order_number,
        user_id=order.user_id,
        subtotal=float(order.subtotal),
        discount_total=float(order.discount_total),
        total_amount=float(order.total_amount),
        status=order.status,
        is_demo=bool(order.is_demo),
        shipping_address=order.shipping_address,
        created_at=order.created_at,
        items=items_out,
    )


@router.post("/orders/checkout", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def demo_checkout(
    payload: CheckoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, user.id)
    cart_items = (
        db.query(CartItem)
        .options(joinedload(CartItem.product))
        .filter(CartItem.cart_id == cart.id)
        .all()
    )
    if not cart_items:
        raise AppError("Your cart is empty", code="EMPTY_CART")

    subtotal = 0.0
    total = 0.0
    order_items: List[OrderItem] = []
    purchased_product_ids: List[int] = []

    for ci in cart_items:
        prod = ci.product
        if prod is None or not prod.is_active:
            raise AppError("One or more products in your cart are unavailable", code="ITEM_UNAVAILABLE")
        if prod.stock_quantity < ci.quantity:
            raise AppError(f"Insufficient stock for {prod.title}", code="OUT_OF_STOCK")
        unit_price = float(prod.price)
        final_unit = float(prod.final_price)
        line_total = round(final_unit * ci.quantity, 2)
        subtotal += unit_price * ci.quantity
        total += line_total
        prod.stock_quantity -= ci.quantity
        order_items.append(
            OrderItem(
                product_id=prod.id,
                quantity=ci.quantity,
                unit_price=unit_price,
                discount_percent=float(prod.discount_percent),
                line_total=line_total,
            )
        )
        purchased_product_ids.append(prod.id)

    subtotal = round(subtotal, 2)
    total = round(total, 2)
    order_number = f"DEMO-{uuid.uuid4().hex[:10].upper()}"
    order = Order(
        order_number=order_number,
        user_id=user.id,
        subtotal=subtotal,
        discount_total=round(max(0.0, subtotal - total), 2),
        total_amount=total,
        status="confirmed",
        is_demo=True,
        shipping_address=payload.shipping_address,
        items=order_items,
    )
    db.add(order)
    for ci in cart_items:
        db.delete(ci)
    db.commit()

    # Track purchase events for recommendation & analytics pipelines
    for pid in purchased_product_ids:
        record_event(
            db,
            event_type="purchase",
            product_id=pid,
            user_id=user.id,
            metadata={"order_number": order_number, "is_demo": True},
        )
    cache_service.invalidate_recommendations()

    hydrated = (
        db.query(Order)
        .options(joinedload(Order.items).joinedload(OrderItem.product).joinedload(Product.images))
        .filter(Order.id == order.id)
        .first()
    )
    return _serialize_order(hydrated)


@router.get("/orders", response_model=List[OrderOut])
def list_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orders = (
        db.query(Order)
        .options(joinedload(Order.items).joinedload(OrderItem.product).joinedload(Product.images))
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return [_serialize_order(o) for o in orders]
