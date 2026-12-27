from typing import Optional
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.models.cart import Cart, CartItem


class CartRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_user_cart(self, user_id: uuid.UUID, *, lock: bool = False) -> Optional[Cart]:
        stmt = (
            select(Cart)
            .options(
                joinedload(Cart.restaurant),
                joinedload(Cart.items).joinedload(CartItem.dish),
            )
            .where(Cart.user_id == user_id)
        )
        if lock:
            stmt = stmt.with_for_update(of=Cart)
        return self.db.scalar(stmt)

    def get_or_create_cart(self, user_id: uuid.UUID, *, lock: bool = False) -> Cart:
        cart = self.get_user_cart(user_id, lock=lock)
        if cart is None:
            cart = Cart(user_id=user_id, restaurant_id=None)
            self.db.add(cart)
            self.db.flush()
            if lock:
                cart = self.get_user_cart(user_id, lock=True)
                assert cart is not None
        return cart

    def get_cart_item_by_id(self, cart_id: uuid.UUID, item_id: uuid.UUID) -> Optional[CartItem]:
        stmt = select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart_id)
        return self.db.scalar(stmt)

    def get_cart_item_by_dish(self, cart_id: uuid.UUID, dish_id: str) -> Optional[CartItem]:
        stmt = select(CartItem).where(CartItem.cart_id == cart_id, CartItem.dish_id == dish_id)
        return self.db.scalar(stmt)

    def clear_cart_items(self, cart: Cart) -> None:
        self.db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.restaurant_id = None
        self.db.flush()
