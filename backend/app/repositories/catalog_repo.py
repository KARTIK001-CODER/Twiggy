from typing import Optional

from sqlalchemy import Integer, cast, exists, func, null, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.catalog import Dish, Restaurant
from app.services.eta import AVG_DELIVERY_SPEED_KMH, EARTH_RADIUS_KM, MIN_TRAVEL_MINUTES, ROAD_DETOUR_FACTOR


class CatalogRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_restaurants(
        self,
        *,
        city: Optional[str] = None,
        cuisine: Optional[str] = None,
        vegetarian: Optional[bool] = None,
        max_price: Optional[int] = None,
        min_rating: Optional[float] = None,
        max_eta: Optional[int] = None,
        is_open: Optional[bool] = None,
        search: Optional[str] = None,
        delivery_lat: Optional[float] = None,
        delivery_lng: Optional[float] = None,
        sort_by: str = "rating",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Restaurant, Optional[int]]], int]:
        min_prep_subq = (
            select(
                Dish.restaurant_id.label("restaurant_id"),
                func.coalesce(func.min(Dish.prep_minutes), 15).label("min_prep"),
            )
            .group_by(Dish.restaurant_id)
            .subquery()
        )

        eta_expr = None
        if delivery_lat is not None and delivery_lng is not None:
            cos_arg = (
                func.cos(func.radians(delivery_lat))
                * func.cos(func.radians(Restaurant.lat))
                * func.cos(func.radians(Restaurant.lng) - func.radians(delivery_lng))
                + func.sin(func.radians(delivery_lat)) * func.sin(func.radians(Restaurant.lat))
            )
            clamped = func.least(1.0, func.greatest(-1.0, cos_arg))
            dist_km = EARTH_RADIUS_KM * func.acos(clamped)
            travel_min = func.greatest(
                MIN_TRAVEL_MINUTES,
                cast(func.ceil((dist_km * ROAD_DETOUR_FACTOR / AVG_DELIVERY_SPEED_KMH) * 60.0), Integer),
            )
            eta_expr = func.coalesce(min_prep_subq.c.min_prep, 15) + travel_min

        filters = []
        if city:
            filters.append(func.lower(Restaurant.city) == city.strip().lower())
        if cuisine:
            filters.append(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
        if is_open is not None:
            filters.append(Restaurant.is_open.is_(is_open))
        if min_rating is not None:
            filters.append(Restaurant.rating >= min_rating)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    Restaurant.name.ilike(pattern),
                    Restaurant.cuisine.ilike(pattern),
                    Restaurant.city.ilike(pattern),
                )
            )
        if vegetarian:
            filters.append(
                exists().where(Dish.restaurant_id == Restaurant.id, Dish.veg_type == "veg")
            )
        if max_price is not None:
            filters.append(
                exists().where(Dish.restaurant_id == Restaurant.id, Dish.price <= max_price)
            )
        if max_eta is not None and eta_expr is not None:
            filters.append(eta_expr <= max_eta)

        base_stmt = (
            select(Restaurant, eta_expr.label("eta_minutes") if eta_expr is not None else null().label("eta_minutes"))
            .outerjoin(min_prep_subq, min_prep_subq.c.restaurant_id == Restaurant.id)
            .where(*filters)
        )

        count_stmt = select(func.count()).select_from(base_stmt.subquery())
        total = int(self.db.scalar(count_stmt) or 0)

        if sort_by == "eta" and eta_expr is not None:
            order_clause = [eta_expr.asc(), Restaurant.rating.desc()]
        elif sort_by == "price_band":
            order_clause = [Restaurant.price_band.asc(), Restaurant.rating.desc()]
        elif sort_by == "name":
            order_clause = [Restaurant.name.asc()]
        else:
            order_clause = [Restaurant.rating.desc(), Restaurant.id.asc()]

        offset = (page - 1) * page_size
        rows = self.db.execute(
            base_stmt.order_by(*order_clause).offset(offset).limit(page_size)
        ).all()
        return [(row[0], int(row[1]) if row[1] is not None else None) for row in rows], total

    def get_restaurant(self, restaurant_id: str) -> Optional[Restaurant]:
        return self.db.get(Restaurant, restaurant_id)

    def list_restaurant_menu(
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
    ) -> tuple[list[Dish], int]:
        filters = [Dish.restaurant_id == restaurant_id]
        if veg_type:
            filters.append(Dish.veg_type == veg_type)
        if jain_friendly is not None:
            filters.append(Dish.jain_friendly.is_(jain_friendly))
        if max_spice_level is not None:
            filters.append(Dish.spice_level <= max_spice_level)
        if max_price is not None:
            filters.append(Dish.price <= max_price)
        if search:
            filters.append(Dish.name.ilike(f"%{search.strip()}%"))
        if exclude_allergens:
            for allergen in exclude_allergens:
                cleaned = allergen.strip().lower()
                if cleaned:
                    filters.append(~Dish.allergens.contains([cleaned]))

        count_stmt = select(func.count()).select_from(Dish).where(*filters)
        total = int(self.db.scalar(count_stmt) or 0)

        offset = (page - 1) * page_size
        stmt = (
            select(Dish)
            .where(*filters)
            .order_by(Dish.rating.desc(), Dish.id.asc())
            .offset(offset)
            .limit(page_size)
        )
        items = list(self.db.scalars(stmt).all())
        return items, total

    def get_dish(self, dish_id: str) -> Optional[Dish]:
        stmt = select(Dish).options(joinedload(Dish.restaurant)).where(Dish.id == dish_id)
        return self.db.scalar(stmt)
