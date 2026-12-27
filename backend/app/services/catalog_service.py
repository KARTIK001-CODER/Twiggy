from typing import Optional

from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.models.catalog import Dish, Restaurant
from app.models.user import User
from app.repositories.catalog_repo import CatalogRepository
from app.repositories.user_repo import UserRepository
from app.services.eta import estimate_delivery_eta_minutes


class CatalogService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.catalog = CatalogRepository(db)
        self.users = UserRepository(db)

    def _resolve_delivery_coords(
        self,
        user: Optional[User],
        lat: Optional[float],
        lng: Optional[float],
    ) -> tuple[Optional[float], Optional[float]]:
        if (lat is None) != (lng is None):
            raise DomainError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="INVALID_COORDINATES",
                message="Both lat and lng must be provided together.",
            )
        if lat is not None and lng is not None:
            return lat, lng
        if user is not None:
            default_addr = self.users.get_default_address(user.id)
            if default_addr is not None:
                return default_addr.lat, default_addr.lng
        return None, None

    def discover_restaurants(
        self,
        *,
        user: Optional[User] = None,
        city: Optional[str] = None,
        cuisine: Optional[str] = None,
        vegetarian: Optional[bool] = None,
        max_price: Optional[int] = None,
        min_rating: Optional[float] = None,
        max_eta: Optional[int] = None,
        is_open: Optional[bool] = None,
        search: Optional[str] = None,
        lat: Optional[float] = None,
        lng: Optional[float] = None,
        sort_by: str = "rating",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Restaurant, Optional[int]]], int]:
        delivery_lat, delivery_lng = self._resolve_delivery_coords(user, lat, lng)
        if max_eta is not None and (delivery_lat is None or delivery_lng is None):
            raise DomainError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="DELIVERY_LOCATION_REQUIRED",
                message="Delivery coordinates (lat, lng) or a saved default address are required to filter by max_eta.",
            )

        return self.catalog.list_restaurants(
            city=city,
            cuisine=cuisine,
            vegetarian=vegetarian,
            max_price=max_price,
            min_rating=min_rating,
            max_eta=max_eta,
            is_open=is_open,
            search=search,
            delivery_lat=delivery_lat,
            delivery_lng=delivery_lng,
            sort_by=sort_by,
            page=page,
            page_size=page_size,
        )

    def get_restaurant(
        self,
        restaurant_id: str,
        *,
        user: Optional[User] = None,
        lat: Optional[float] = None,
        lng: Optional[float] = None,
    ) -> tuple[Restaurant, Optional[int]]:
        restaurant = self.catalog.get_restaurant(restaurant_id)
        if restaurant is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="RESTAURANT_NOT_FOUND",
                message=f"Restaurant '{restaurant_id}' was not found.",
            )
        delivery_lat, delivery_lng = self._resolve_delivery_coords(user, lat, lng)
        eta: Optional[int] = None
        if delivery_lat is not None and delivery_lng is not None:
            eta = estimate_delivery_eta_minutes(
                prep_minutes=15,
                restaurant_lat=restaurant.lat,
                restaurant_lng=restaurant.lng,
                delivery_lat=delivery_lat,
                delivery_lng=delivery_lng,
            )
        return restaurant, eta

    def get_restaurant_menu(
        self,
        restaurant_id: str,
        *,
        veg_type: Optional[str] = None,
        jain_friendly: Optional[bool] = None,
        max_spice_level: Optional[int] = None,
        exclude_allergens: Optional[list[str]] = None,
        max_price: Optional[int] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[Restaurant, list[Dish], int]:
        restaurant = self.catalog.get_restaurant(restaurant_id)
        if restaurant is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="RESTAURANT_NOT_FOUND",
                message=f"Restaurant '{restaurant_id}' was not found.",
            )
        dishes, total = self.catalog.list_restaurant_menu(
            restaurant_id,
            veg_type=veg_type,
            jain_friendly=jain_friendly,
            max_spice_level=max_spice_level,
            exclude_allergens=exclude_allergens,
            max_price=max_price,
            search=search,
            page=page,
            page_size=page_size,
        )
        return restaurant, dishes, total

    def get_dish(self, dish_id: str) -> Dish:
        dish = self.catalog.get_dish(dish_id)
        if dish is None:
            raise DomainError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="DISH_NOT_FOUND",
                message=f"Dish '{dish_id}' was not found.",
            )
        return dish
