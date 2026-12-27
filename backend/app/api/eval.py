import secrets
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.db.session import get_db
from app.models.catalog import Restaurant
from app.repositories.user_repo import UserRepository
from app.schemas.commerce import EvalTokenRequest, EvalTokenResponse

router = APIRouter(prefix="/eval", tags=["evaluation"])


@router.post("/token", response_model=EvalTokenResponse, status_code=status.HTTP_201_CREATED)
def create_eval_token(
    payload: EvalTokenRequest,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    """Create an isolated evaluation user + profile + default address and return a Bearer JWT."""
    users = UserRepository(db)
    eval_email = f"eval_{uuid.uuid4()}@eval.twiggy.local"
    random_secret = secrets.token_urlsafe(24)

    user = users.create_user(
        email=eval_email,
        password_hash=hash_password(random_secret),
        full_name=f"Eval User ({payload.city})",
        diet_preference=payload.diet,
        allergens=payload.allergens,
        default_city=payload.city,
        default_budget_inr=payload.budget,
    )

    # Resolve real coordinates from dataset for the requested city (fallback to first dataset restaurant)
    city_restaurant = db.scalar(
        select(Restaurant)
        .where(func.lower(Restaurant.city) == payload.city.strip().lower())
        .order_by(Restaurant.id.asc())
        .limit(1)
    )
    if city_restaurant is None:
        city_restaurant = db.scalar(select(Restaurant).order_by(Restaurant.id.asc()).limit(1))

    if city_restaurant is not None:
        users.create_address(
            user_id=user.id,
            label="Eval Default",
            address_line=f"Eval Delivery Point, {payload.city}",
            city=payload.city,
            lat=city_restaurant.lat,
            lng=city_restaurant.lng,
            is_default=True,
        )

    db.commit()
    token = create_access_token(user.id, user.email)
    return EvalTokenResponse(token=token)
