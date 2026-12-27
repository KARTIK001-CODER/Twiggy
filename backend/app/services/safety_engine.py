from __future__ import annotations

import hashlib
import secrets
from typing import TYPE_CHECKING, Any, Optional
import uuid

from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.models.cart import Cart
from app.models.catalog import Dish
from app.models.user import User

if TYPE_CHECKING:
    from app.services.cart_service import ComputedCart

DIET_COMPATIBILITY: dict[str, set[str]] = {
    "veg": {"veg"},
    "egg": {"veg", "egg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
    "jain": {"veg"},
}


def hash_confirmation_id(confirmation_id: str) -> str:
    """Hash a raw confirmation ID using SHA-256 so raw secrets are never stored or logged."""
    return hashlib.sha256(confirmation_id.encode("utf-8")).hexdigest()


def generate_confirmation_id() -> str:
    """Generate a cryptographically secure random confirmation ID."""
    return secrets.token_urlsafe(32)


class SafetyEngine:
    """Centralized, LLM-independent safety validation engine for all ordering operations."""

    @staticmethod
    def validate_restaurant_open(dish_or_restaurant_open: bool, restaurant_name: str) -> None:
        if not dish_or_restaurant_open:
            raise DomainError(
                status_code=status.HTTP_409_CONFLICT,
                code="RESTAURANT_CLOSED",
                message=f"Restaurant '{restaurant_name}' is currently closed.",
            )

    @staticmethod
    def validate_dish_for_user(user: User, dish: Dish) -> None:
        """Validate restaurant availability, dietary restrictions, and allergens for a dish."""
        if dish.restaurant is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="RESTAURANT_NOT_FOUND",
                message="Parent restaurant was not found for dish.",
            )
        SafetyEngine.validate_restaurant_open(dish.restaurant.is_open, dish.restaurant.name)

        profile = user.profile
        if profile is None:
            return

        # 1. Dietary restriction validation (fail closed on missing/ambiguous metadata)
        if profile.diet_preference:
            diet = profile.diet_preference.strip().lower()
            allowed_veg_types = DIET_COMPATIBILITY.get(diet)
            if allowed_veg_types is None:
                raise DomainError(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    code="DIETARY_RESTRICTION_VIOLATION",
                    message=f"Unsupported dietary profile '{profile.diet_preference}'.",
                )

            dish_veg_type = dish.veg_type.strip().lower() if isinstance(dish.veg_type, str) else None
            if not dish_veg_type or dish_veg_type not in allowed_veg_types:
                raise DomainError(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    code="DIETARY_RESTRICTION_VIOLATION",
                    message=f"Dish '{dish.name}' ({dish_veg_type or 'unknown'}) is incompatible with '{diet}' diet.",
                    details={
                        "dish_id": dish.id,
                        "dish_name": dish.name,
                        "dish_veg_type": dish_veg_type,
                        "user_diet": diet,
                    },
                )

            if diet == "jain" and dish.jain_friendly is not True:
                raise DomainError(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    code="DIETARY_RESTRICTION_VIOLATION",
                    message=f"Dish '{dish.name}' is not marked Jain-friendly.",
                    details={
                        "dish_id": dish.id,
                        "dish_name": dish.name,
                        "jain_friendly": dish.jain_friendly,
                        "user_diet": diet,
                    },
                )

        # 2. Allergen validation (fail closed if user has allergens and dish metadata is missing)
        user_allergens = {
            str(a).strip().lower()
            for a in (profile.allergens or [])
            if a is not None and str(a).strip()
        }
        if user_allergens:
            if dish.allergens is None:
                raise DomainError(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    code="ALLERGEN_METADATA_MISSING",
                    message=f"Allergen metadata is missing for dish '{dish.name}'; failing closed.",
                    details={"dish_id": dish.id, "dish_name": dish.name},
                )
            dish_allergens = {
                str(a).strip().lower()
                for a in dish.allergens
                if a is not None and str(a).strip()
            }
            conflicts = sorted(user_allergens & dish_allergens)
            if conflicts:
                raise DomainError(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    code="ALLERGEN_CONFLICT",
                    message=f"Dish '{dish.name}' contains restricted allergen(s): {', '.join(conflicts)}.",
                    details={
                        "dish_id": dish.id,
                        "dish_name": dish.name,
                        "conflicting_allergens": conflicts,
                    },
                )

    @staticmethod
    def validate_cart_for_user(user: User, cart: Cart) -> None:
        """Validate restaurant availability and every item in the cart against user safety rules."""
        if not cart.items or cart.restaurant is None:
            raise DomainError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="EMPTY_CART",
                message="Cart is empty.",
            )
        SafetyEngine.validate_restaurant_open(cart.restaurant.is_open, cart.restaurant.name)
        for item in cart.items:
            SafetyEngine.validate_dish_for_user(user, item.dish)

    @staticmethod
    def validate_budget(
        user: User,
        total_inr: int,
        request_budget_inr: Optional[int] = None,
    ) -> Optional[int]:
        """Enforce user default budget and optional request budget. Returns effective budget."""
        default_budget = user.profile.default_budget_inr if user.profile else None
        if default_budget is not None and request_budget_inr is not None:
            effective_budget = min(default_budget, request_budget_inr)
        elif request_budget_inr is not None:
            effective_budget = request_budget_inr
        else:
            effective_budget = default_budget

        if effective_budget is not None and total_inr > effective_budget:
            raise DomainError(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                code="BUDGET_EXCEEDED",
                message=f"Order total ₹{total_inr} exceeds budget limit of ₹{effective_budget}.",
                details={"total_inr": total_inr, "budget_inr": effective_budget},
            )
        return effective_budget

    @staticmethod
    def requires_high_value_confirmation(total_inr: int) -> bool:
        return total_inr > get_settings().HIGH_VALUE_ORDER_THRESHOLD_INR

    @staticmethod
    def build_cart_snapshot(
        cart: Cart,
        totals: ComputedCart,
        address_id: uuid.UUID,
    ) -> dict[str, Any]:
        return {
            "restaurant_id": cart.restaurant_id,
            "address_id": str(address_id),
            "subtotal_inr": totals.subtotal_inr,
            "delivery_fee_inr": totals.delivery_fee_inr,
            "tax_inr": totals.tax_inr,
            "total_inr": totals.total_inr,
            "items": sorted(
                [
                    {
                        "dish_id": item.dish_id,
                        "quantity": item.quantity,
                        "unit_price_inr": item.unit_price_inr,
                    }
                    for item in totals.items
                ],
                key=lambda x: x["dish_id"],
            ),
        }
