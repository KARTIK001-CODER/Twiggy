from dataclasses import dataclass
from typing import Optional
import uuid

from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.cart import Cart, CartItem
from app.models.user import User
from app.repositories.cart_repo import CartRepository
from app.repositories.catalog_repo import CatalogRepository
from app.services.safety_engine import SafetyEngine

MAX_ITEM_QUANTITY = 20
DELIVERY_FEE_INR = 30
TAX_RATE = 0.05


@dataclass
class ComputedCartItem:
    id: uuid.UUID
    dish_id: str
    dish_name: str
    unit_price_inr: int
    quantity: int
    line_total_inr: int
    prep_minutes: int


@dataclass
class ComputedCart:
    id: Optional[uuid.UUID]
    restaurant_id: Optional[str]
    restaurant_name: Optional[str]
    restaurant_is_open: Optional[bool]
    items: list[ComputedCartItem]
    subtotal_inr: int
    delivery_fee_inr: int
    tax_inr: int
    total_inr: int


def compute_cart_totals(cart: Optional[Cart]) -> ComputedCart:
    if cart is None or not cart.items:
        return ComputedCart(
            id=cart.id if cart else None,
            restaurant_id=None,
            restaurant_name=None,
            restaurant_is_open=None,
            items=[],
            subtotal_inr=0,
            delivery_fee_inr=0,
            tax_inr=0,
            total_inr=0,
        )

    computed_items: list[ComputedCartItem] = []
    subtotal = 0
    for item in cart.items:
        line_total = item.dish.price * item.quantity
        subtotal += line_total
        computed_items.append(
            ComputedCartItem(
                id=item.id,
                dish_id=item.dish_id,
                dish_name=item.dish.name,
                unit_price_inr=item.dish.price,
                quantity=item.quantity,
                line_total_inr=line_total,
                prep_minutes=item.dish.prep_minutes,
            )
        )

    delivery_fee = DELIVERY_FEE_INR if subtotal > 0 else 0
    tax = round(subtotal * TAX_RATE)
    total = subtotal + delivery_fee + tax
    return ComputedCart(
        id=cart.id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=cart.restaurant.name if cart.restaurant else None,
        restaurant_is_open=cart.restaurant.is_open if cart.restaurant else None,
        items=computed_items,
        subtotal_inr=subtotal,
        delivery_fee_inr=delivery_fee,
        tax_inr=tax,
        total_inr=total,
    )


class CartService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.carts = CartRepository(db)
        self.catalog = CatalogRepository(db)

    def get_cart(self, user: User) -> ComputedCart:
        cart = self.carts.get_user_cart(user.id, lock=False)
        return compute_cart_totals(cart)

    def add_item(
        self,
        user: User,
        *,
        dish_id: str,
        quantity: int,
        replace_cart: bool = False,
    ) -> ComputedCart:
        if quantity < 1 or quantity > MAX_ITEM_QUANTITY:
            raise DomainError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_QUANTITY",
                message=f"Quantity must be between 1 and {MAX_ITEM_QUANTITY}.",
            )

        dish = self.catalog.get_dish(dish_id)
        if dish is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="DISH_NOT_FOUND",
                message=f"Dish '{dish_id}' was not found.",
            )
        SafetyEngine.validate_dish_for_user(user, dish)

        cart = self.carts.get_or_create_cart(user.id, lock=True)
        if cart.restaurant_id is not None and cart.restaurant_id != dish.restaurant_id:
            if not replace_cart:
                raise DomainError(
                    status_code=status.HTTP_409_CONFLICT,
                    code="CART_RESTAURANT_MISMATCH",
                    message="Your cart contains items from another restaurant. Clear cart or pass replace_cart=true.",
                    details={"current_restaurant_id": cart.restaurant_id, "requested_restaurant_id": dish.restaurant_id},
                )
            self.carts.clear_cart_items(cart)

        cart.restaurant_id = dish.restaurant_id
        existing_item = self.carts.get_cart_item_by_dish(cart.id, dish.id)
        if existing_item is not None:
            new_qty = existing_item.quantity + quantity
            if new_qty > MAX_ITEM_QUANTITY:
                raise DomainError(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="INVALID_QUANTITY",
                    message=f"Item quantity cannot exceed {MAX_ITEM_QUANTITY}.",
                )
            existing_item.quantity = new_qty
        else:
            self.db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))

        self.db.commit()
        self.db.expire_all()
        updated = self.carts.get_user_cart(user.id, lock=False)
        return compute_cart_totals(updated)

    def update_item_quantity(self, user: User, *, item_id: uuid.UUID, quantity: int) -> ComputedCart:
        if quantity < 0 or quantity > MAX_ITEM_QUANTITY:
            raise DomainError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_QUANTITY",
                message=f"Quantity must be between 0 and {MAX_ITEM_QUANTITY}.",
            )

        cart = self.carts.get_user_cart(user.id, lock=True)
        if cart is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="CART_ITEM_NOT_FOUND",
                message="Cart item was not found.",
            )

        item = self.carts.get_cart_item_by_id(cart.id, item_id)
        if item is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="CART_ITEM_NOT_FOUND",
                message="Cart item was not found.",
            )

        if quantity == 0:
            self.db.delete(item)
            self.db.flush()
            remaining = [ci for ci in cart.items if ci.id != item.id]
            if not remaining:
                cart.restaurant_id = None
        else:
            item.quantity = quantity

        self.db.commit()
        self.db.expire_all()
        updated = self.carts.get_user_cart(user.id, lock=False)
        return compute_cart_totals(updated)

    def remove_item(self, user: User, *, item_id: uuid.UUID) -> ComputedCart:
        return self.update_item_quantity(user, item_id=item_id, quantity=0)

    def clear_cart(self, user: User) -> ComputedCart:
        cart = self.carts.get_user_cart(user.id, lock=True)
        if cart is not None:
            self.carts.clear_cart_items(cart)
            self.db.commit()
            self.db.expire_all()
        refreshed = self.carts.get_user_cart(user.id, lock=False)
        return compute_cart_totals(refreshed)
