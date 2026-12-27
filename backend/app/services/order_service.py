from datetime import timedelta
from typing import Any, Optional
import uuid

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.db.base import utc_now
from app.models.order import Order, OrderConfirmation, OrderItem
from app.models.user import User
from app.repositories.cart_repo import CartRepository
from app.repositories.order_repo import OrderRepository
from app.repositories.user_repo import UserRepository
from app.services.cart_service import ComputedCart, compute_cart_totals
from app.services.eta import estimate_delivery_eta_minutes
from app.services.safety_engine import (
    SafetyEngine,
    generate_confirmation_id,
    hash_confirmation_id,
)

CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}


class OrderService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.orders = OrderRepository(db)
        self.carts = CartRepository(db)
        self.users = UserRepository(db)

    def place_order(
        self,
        user: User,
        *,
        address_id: Optional[uuid.UUID] = None,
        idempotency_key: Optional[str] = None,
    ) -> tuple[Order, bool]:
        """Create an order in PLACED status from the user's active cart. Returns (order, created)."""
        if idempotency_key:
            existing = self.orders.get_by_idempotency_key(user.id, idempotency_key)
            if existing is not None:
                return existing, False

        cart = self.carts.get_user_cart(user.id, lock=True)
        if cart is None or not cart.items or cart.restaurant is None:
            raise DomainError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="EMPTY_CART",
                message="Cannot place an order with an empty cart.",
            )

        SafetyEngine.validate_cart_for_user(user, cart)

        if address_id is not None:
            address = self.users.get_address(user.id, address_id)
            if address is None:
                raise DomainError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="ADDRESS_NOT_FOUND",
                    message="Delivery address was not found for this user.",
                )
        else:
            address = self.users.get_default_address(user.id)
            if address is None:
                raise DomainError(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="DELIVERY_ADDRESS_REQUIRED",
                    message="A delivery address is required to place an order.",
                )

        totals = compute_cart_totals(cart)
        SafetyEngine.validate_budget(user, totals.total_inr)
        max_prep = max(item.prep_minutes for item in totals.items)
        eta_minutes = estimate_delivery_eta_minutes(
            prep_minutes=max_prep,
            restaurant_lat=cart.restaurant.lat,
            restaurant_lng=cart.restaurant.lng,
            delivery_lat=address.lat,
            delivery_lng=address.lng,
        )

        address_snapshot = {
            "id": str(address.id),
            "label": address.label,
            "address_line": address.address_line,
            "city": address.city,
            "lat": address.lat,
            "lng": address.lng,
        }

        order = Order(
            user_id=user.id,
            restaurant_id=cart.restaurant.id,
            address_id=address.id,
            status="PLACED",
            subtotal_inr=totals.subtotal_inr,
            delivery_fee_inr=totals.delivery_fee_inr,
            tax_inr=totals.tax_inr,
            total_inr=totals.total_inr,
            estimated_eta_minutes=eta_minutes,
            delivery_address_snapshot=address_snapshot,
            idempotency_key=idempotency_key,
        )
        self.db.add(order)
        self.db.flush()

        for item in totals.items:
            self.db.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=item.dish_id,
                    dish_name_snapshot=item.dish_name,
                    unit_price_inr=item.unit_price_inr,
                    quantity=item.quantity,
                    line_total_inr=item.line_total_inr,
                )
            )

        self.orders.add_status_history(
            order.id,
            from_status=None,
            to_status="PLACED",
            note="Order placed by customer",
        )
        self.carts.clear_cart_items(cart)

        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            if idempotency_key:
                existing = self.orders.get_by_idempotency_key(user.id, idempotency_key)
                if existing is not None:
                    return existing, False
            raise

        created_order = self.orders.get_by_id(order.id)
        assert created_order is not None
        return created_order, True

    def preview_order(
        self,
        user: User,
        *,
        address_id: Optional[uuid.UUID] = None,
        max_budget_inr: Optional[int] = None,
    ) -> dict[str, Any]:
        """Validate safety/budget rules and create a single-use, expiring confirmation snapshot."""
        cart = self.carts.get_user_cart(user.id, lock=True)
        if cart is None or not cart.items or cart.restaurant is None:
            raise DomainError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="EMPTY_CART",
                message="Cannot preview an order with an empty cart.",
            )

        SafetyEngine.validate_cart_for_user(user, cart)

        if address_id is not None:
            address = self.users.get_address(user.id, address_id)
            if address is None:
                raise DomainError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="ADDRESS_NOT_FOUND",
                    message="Delivery address was not found for this user.",
                )
        else:
            address = self.users.get_default_address(user.id)
            if address is None:
                raise DomainError(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    code="DELIVERY_ADDRESS_REQUIRED",
                    message="A delivery address is required to preview an order.",
                )

        totals: ComputedCart = compute_cart_totals(cart)
        SafetyEngine.validate_budget(user, totals.total_inr, request_budget_inr=max_budget_inr)

        max_prep = max(item.prep_minutes for item in totals.items)
        eta_minutes = estimate_delivery_eta_minutes(
            prep_minutes=max_prep,
            restaurant_lat=cart.restaurant.lat,
            restaurant_lng=cart.restaurant.lng,
            delivery_lat=address.lat,
            delivery_lng=address.lng,
        )

        snapshot = SafetyEngine.build_cart_snapshot(cart, totals, address.id)
        if max_budget_inr is not None:
            snapshot["max_budget_inr"] = max_budget_inr

        settings = get_settings()
        raw_confirmation_id = generate_confirmation_id()
        expires_at = utc_now() + timedelta(seconds=settings.CONFIRMATION_TTL_SECONDS)
        requires_hv = SafetyEngine.requires_high_value_confirmation(totals.total_inr)

        confirmation = OrderConfirmation(
            user_id=user.id,
            cart_id=cart.id,
            token_hash=hash_confirmation_id(raw_confirmation_id),
            cart_snapshot=snapshot,
            requires_high_value_confirmation=requires_hv,
            is_consumed=False,
            expires_at=expires_at,
        )
        self.db.add(confirmation)
        self.db.commit()

        warnings: list[str] = []
        if requires_hv:
            warnings.append(
                f"Order total ₹{totals.total_inr} exceeds ₹{settings.HIGH_VALUE_ORDER_THRESHOLD_INR}. "
                "Additional explicit confirmation (high_value_confirmed=true) is required to place this order."
            )

        return {
            "confirmation_id": raw_confirmation_id,
            "expires_at": expires_at,
            "restaurant_id": cart.restaurant.id,
            "restaurant_name": cart.restaurant.name,
            "address_id": address.id,
            "delivery_address": {
                "id": str(address.id),
                "label": address.label,
                "address_line": address.address_line,
                "city": address.city,
                "lat": address.lat,
                "lng": address.lng,
            },
            "totals": totals,
            "estimated_eta_minutes": eta_minutes,
            "requires_high_value_confirmation": requires_hv,
            "high_value_threshold_inr": settings.HIGH_VALUE_ORDER_THRESHOLD_INR,
            "warnings": warnings,
        }

    def place_confirmed_order(
        self,
        user: User,
        *,
        confirmation_id: str,
        high_value_confirmed: bool = False,
        idempotency_key: Optional[str] = None,
    ) -> tuple[Order, bool]:
        """Atomically consume a single-use confirmation ID and place the order."""
        if idempotency_key:
            existing = self.orders.get_by_idempotency_key(user.id, idempotency_key)
            if existing is not None:
                return existing, False

        token_hash = hash_confirmation_id(confirmation_id)
        confirmation = self.orders.get_confirmation_by_token_hash(token_hash, lock=True)
        if confirmation is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="INVALID_CONFIRMATION",
                message="Order confirmation ID is invalid.",
            )
        if confirmation.user_id != user.id:
            raise DomainError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN",
                message="You do not have permission to use this confirmation ID.",
            )
        if confirmation.is_consumed:
            raise DomainError(
                status_code=status.HTTP_409_CONFLICT,
                code="CONFIRMATION_ALREADY_USED",
                message="This confirmation ID has already been used.",
            )
        if utc_now() > confirmation.expires_at:
            raise DomainError(
                status_code=status.HTTP_410_GONE,
                code="CONFIRMATION_EXPIRED",
                message="This confirmation ID has expired. Please preview your order again.",
            )
        if confirmation.requires_high_value_confirmation and not high_value_confirmed:
            raise DomainError(
                status_code=status.HTTP_409_CONFLICT,
                code="HIGH_VALUE_CONFIRMATION_REQUIRED",
                message="Orders exceeding ₹2,000 require explicit high_value_confirmed=true.",
            )

        cart = self.carts.get_user_cart(user.id, lock=True)
        if cart is None or not cart.items or cart.restaurant is None:
            raise DomainError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="EMPTY_CART",
                message="Cart is empty or no longer matches the preview.",
            )

        snapshot = confirmation.cart_snapshot
        address_id = uuid.UUID(snapshot["address_id"])
        totals = compute_cart_totals(cart)
        current_snapshot = SafetyEngine.build_cart_snapshot(cart, totals, address_id)
        expected_comparable = {k: v for k, v in snapshot.items() if k != "max_budget_inr"}
        if current_snapshot != expected_comparable:
            raise DomainError(
                status_code=status.HTTP_409_CONFLICT,
                code="CART_MODIFIED_AFTER_PREVIEW",
                message="Your cart changed after preview. Please generate a new order preview.",
            )

        SafetyEngine.validate_cart_for_user(user, cart)
        SafetyEngine.validate_budget(
            user,
            totals.total_inr,
            request_budget_inr=snapshot.get("max_budget_inr"),
        )

        address = self.users.get_address(user.id, address_id)
        if address is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="ADDRESS_NOT_FOUND",
                message="Delivery address was not found.",
            )

        max_prep = max(item.prep_minutes for item in totals.items)
        eta_minutes = estimate_delivery_eta_minutes(
            prep_minutes=max_prep,
            restaurant_lat=cart.restaurant.lat,
            restaurant_lng=cart.restaurant.lng,
            delivery_lat=address.lat,
            delivery_lng=address.lng,
        )

        now = utc_now()
        confirmation.is_consumed = True
        confirmation.confirmed_at = now

        order = Order(
            user_id=user.id,
            restaurant_id=cart.restaurant.id,
            address_id=address.id,
            status="PLACED",
            subtotal_inr=totals.subtotal_inr,
            delivery_fee_inr=totals.delivery_fee_inr,
            tax_inr=totals.tax_inr,
            total_inr=totals.total_inr,
            estimated_eta_minutes=eta_minutes,
            delivery_address_snapshot={
                "id": str(address.id),
                "label": address.label,
                "address_line": address.address_line,
                "city": address.city,
                "lat": address.lat,
                "lng": address.lng,
            },
            idempotency_key=idempotency_key,
            confirmed_at=now,
        )
        self.db.add(order)
        self.db.flush()

        confirmation.order_id = order.id

        for item in totals.items:
            self.db.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=item.dish_id,
                    dish_name_snapshot=item.dish_name,
                    unit_price_inr=item.unit_price_inr,
                    quantity=item.quantity,
                    line_total_inr=item.line_total_inr,
                )
            )

        self.orders.add_status_history(
            order.id,
            from_status=None,
            to_status="PLACED",
            note="Order placed with verified confirmation",
        )
        self.carts.clear_cart_items(cart)
        self.db.commit()

        created_order = self.orders.get_by_id(order.id)
        assert created_order is not None
        return created_order, True

    def list_orders(self, user: User, *, page: int = 1, page_size: int = 20) -> tuple[list[Order], int]:
        return self.orders.list_user_orders(user.id, page=page, page_size=page_size)

    def get_order(self, user: User, order_id: uuid.UUID) -> Order:
        order = self.orders.get_by_id(order_id)
        if order is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="ORDER_NOT_FOUND",
                message="Order was not found.",
            )
        if order.user_id != user.id:
            raise DomainError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN",
                message="You do not have access to this order.",
            )
        return order

    def cancel_order(self, user: User, order_id: uuid.UUID) -> Order:
        order = self.orders.get_by_id(order_id, lock=True)
        if order is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="ORDER_NOT_FOUND",
                message="Order was not found.",
            )
        if order.user_id != user.id:
            raise DomainError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN",
                message="You do not have access to this order.",
            )
        if order.status not in CANCELLABLE_STATUSES:
            raise DomainError(
                status_code=status.HTTP_409_CONFLICT,
                code="ORDER_NOT_CANCELLABLE",
                message=f"Order in '{order.status}' state cannot be cancelled.",
                details={"current_status": order.status},
            )

        prev_status = order.status
        order.status = "CANCELLED"
        self.orders.add_status_history(
            order.id,
            from_status=prev_status,
            to_status="CANCELLED",
            note="Cancelled by customer",
        )
        self.db.commit()
        refreshed = self.orders.get_by_id(order.id)
        assert refreshed is not None
        return refreshed
