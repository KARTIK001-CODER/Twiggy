from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.security import bearer_scheme, extract_access_token, get_current_user
from app.db.session import get_db
from app.models.catalog import Dish, Restaurant
from app.models.user import User
from app.schemas.commerce import (
    DishResponse,
    PaginatedMenuResponse,
    PaginatedRestaurantsResponse,
    RestaurantResponse,
)
from app.services.catalog_service import CatalogService

router = APIRouter(tags=["catalog"])


def _get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if not extract_access_token(request, credentials):
        return None
    return get_current_user(request=request, credentials=credentials, db=db)


def _to_restaurant_response(r: Restaurant, eta_minutes: Optional[int] = None) -> RestaurantResponse:
    return RestaurantResponse(
        id=r.id,
        name=r.name,
        city=r.city,
        cuisine=r.cuisine,
        description=r.description,
        lat=r.lat,
        lng=r.lng,
        rating=r.rating,
        open_hours=r.open_hours,
        is_open=r.is_open,
        price_band=r.price_band,
        estimated_eta_minutes=eta_minutes,
    )


def _to_dish_response(d: Dish, restaurant_is_open: Optional[bool] = None) -> DishResponse:
    return DishResponse(
        id=d.id,
        restaurant_id=d.restaurant_id,
        name=d.name,
        veg_type=d.veg_type,
        jain_friendly=d.jain_friendly,
        spice_level=d.spice_level,
        allergens=list(d.allergens or []),
        price=d.price,
        prep_minutes=d.prep_minutes,
        rating=d.rating,
        restaurant_is_open=restaurant_is_open,
    )


@router.get("/restaurants", response_model=PaginatedRestaurantsResponse)
def list_restaurants(
    city: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    vegetarian: Optional[bool] = Query(default=None),
    max_price: Optional[int] = Query(default=None, ge=0),
    min_rating: Optional[float] = Query(default=None, ge=0.0, le=5.0),
    max_eta: Optional[int] = Query(default=None, ge=1),
    is_open: Optional[bool] = Query(default=None),
    q: Optional[str] = Query(default=None),
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lng: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    sort_by: Literal["rating", "eta", "price_band", "name"] = Query(default="rating"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: Optional[User] = Depends(_get_optional_user),
    db: Session = Depends(get_db),
) -> PaginatedRestaurantsResponse:
    rows, total = CatalogService(db).discover_restaurants(
        user=current_user,
        city=city,
        cuisine=cuisine,
        vegetarian=vegetarian,
        max_price=max_price,
        min_rating=min_rating,
        max_eta=max_eta,
        is_open=is_open,
        search=q,
        lat=lat,
        lng=lng,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )
    return PaginatedRestaurantsResponse(
        items=[_to_restaurant_response(r, eta) for r, eta in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantResponse)
def get_restaurant(
    restaurant_id: str,
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lng: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    current_user: Optional[User] = Depends(_get_optional_user),
    db: Session = Depends(get_db),
) -> RestaurantResponse:
    restaurant, eta = CatalogService(db).get_restaurant(
        restaurant_id, user=current_user, lat=lat, lng=lng
    )
    return _to_restaurant_response(restaurant, eta)


@router.get("/restaurants/{restaurant_id}/menu", response_model=PaginatedMenuResponse)
def get_restaurant_menu(
    restaurant_id: str,
    veg_type: Optional[Literal["veg", "egg", "nonveg"]] = Query(default=None),
    jain_friendly: Optional[bool] = Query(default=None),
    max_spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    exclude_allergens: Optional[list[str]] = Query(default=None),
    max_price: Optional[int] = Query(default=None, ge=0),
    q: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedMenuResponse:
    restaurant, dishes, total = CatalogService(db).get_restaurant_menu(
        restaurant_id,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        max_spice_level=max_spice_level,
        exclude_allergens=exclude_allergens,
        max_price=max_price,
        search=q,
        page=page,
        page_size=page_size,
    )
    return PaginatedMenuResponse(
        restaurant=_to_restaurant_response(restaurant),
        items=[_to_dish_response(d, restaurant.is_open) for d in dishes],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/dishes/{dish_id}", response_model=DishResponse)
def get_dish(dish_id: str, db: Session = Depends(get_db)) -> DishResponse:
    dish = CatalogService(db).get_dish(dish_id)
    return _to_dish_response(dish, dish.restaurant.is_open)
