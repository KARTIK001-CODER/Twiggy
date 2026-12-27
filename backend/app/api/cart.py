import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import (
    AddToCartRequest,
    CartItemResponse,
    CartResponse,
    UpdateCartItemRequest,
)
from app.services.cart_service import CartService, ComputedCart

router = APIRouter(prefix="/cart", tags=["cart"])


def _to_cart_response(cart: ComputedCart) -> CartResponse:
    return CartResponse(
        id=cart.id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=cart.restaurant_name,
        restaurant_is_open=cart.restaurant_is_open,
        items=[
            CartItemResponse(
                id=i.id,
                dish_id=i.dish_id,
                dish_name=i.dish_name,
                unit_price_inr=i.unit_price_inr,
                quantity=i.quantity,
                line_total_inr=i.line_total_inr,
                prep_minutes=i.prep_minutes,
            )
            for i in cart.items
        ],
        subtotal_inr=cart.subtotal_inr,
        delivery_fee_inr=cart.delivery_fee_inr,
        tax_inr=cart.tax_inr,
        total_inr=cart.total_inr,
    )


@router.get("", response_model=CartResponse)
def get_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return _to_cart_response(CartService(db).get_cart(current_user))


@router.post("/items", response_model=CartResponse, status_code=status.HTTP_200_OK)
def add_to_cart(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    cart = CartService(db).add_item(
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        replace_cart=payload.replace_cart,
    )
    return _to_cart_response(cart)


@router.patch("/items/{item_id}", response_model=CartResponse)
def update_cart_item(
    item_id: uuid.UUID,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    cart = CartService(db).update_item_quantity(
        current_user, item_id=item_id, quantity=payload.quantity
    )
    return _to_cart_response(cart)


@router.delete("/items/{item_id}", response_model=CartResponse)
def delete_cart_item(
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    cart = CartService(db).remove_item(current_user, item_id=item_id)
    return _to_cart_response(cart)


@router.delete("", response_model=CartResponse)
def clear_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    return _to_cart_response(CartService(db).clear_cart(current_user))
