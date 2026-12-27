from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import AUTH_COOKIE_NAME, get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import (
    AddressCreateRequest,
    AddressResponse,
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UserProfileResponse,
    UserResponse,
)
from app.services.auth_service import AuthService

router = APIRouter(tags=["auth"])


def _to_user_response(user: User) -> UserResponse:
    profile = None
    if user.profile is not None:
        profile = UserProfileResponse(
            diet_preference=user.profile.diet_preference,
            allergens=list(user.profile.allergens or []),
            default_city=user.profile.default_city,
            default_budget_inr=user.profile.default_budget_inr,
        )
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        profile=profile,
    )


def _set_auth_cookie(response: Response, token: str) -> None:
    is_prod = get_settings().APP_ENV.lower() == "production"
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=is_prod,
        samesite="none" if is_prod else "lax",
        path="/",
    )


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    service = AuthService(db)
    user, token = service.register(
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        diet_preference=payload.diet_preference,
        allergens=payload.allergens,
        default_city=payload.default_city,
        default_budget_inr=payload.default_budget_inr,
    )
    _set_auth_cookie(response, token)
    return AuthResponse(access_token=token, user=_to_user_response(user))


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    service = AuthService(db)
    user, token = service.login(email=payload.email, password=payload.password)
    _set_auth_cookie(response, token)
    return AuthResponse(access_token=token, user=_to_user_response(user))


@router.post("/auth/logout")
def logout(response: Response) -> dict[str, str]:
    is_prod = get_settings().APP_ENV.lower() == "production"
    response.delete_cookie(
        key=AUTH_COOKIE_NAME,
        path="/",
        secure=is_prod,
        samesite="none" if is_prod else "lax",
    )
    return {"status": "logged_out"}


@router.get("/auth/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return _to_user_response(current_user)


@router.patch("/auth/me", response_model=UserResponse)
def update_me(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    user = AuthService(db).update_profile(
        current_user,
        full_name=payload.full_name,
        diet_preference=payload.diet_preference,
        allergens=payload.allergens,
        default_city=payload.default_city,
        default_budget_inr=payload.default_budget_inr,
    )
    return _to_user_response(user)


@router.get("/addresses", response_model=list[AddressResponse])
def list_addresses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AddressResponse]:
    addresses = AuthService(db).list_addresses(current_user)
    return [
        AddressResponse(
            id=a.id,
            label=a.label,
            address_line=a.address_line,
            city=a.city,
            lat=a.lat,
            lng=a.lng,
            is_default=a.is_default,
        )
        for a in addresses
    ]


@router.post("/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED)
def create_address(
    payload: AddressCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    address = AuthService(db).add_address(
        current_user,
        label=payload.label,
        address_line=payload.address_line,
        city=payload.city,
        lat=payload.lat,
        lng=payload.lng,
        is_default=payload.is_default,
    )
    return AddressResponse(
        id=address.id,
        label=address.label,
        address_line=address.address_line,
        city=address.city,
        lat=address.lat,
        lng=address.lng,
        is_default=address.is_default,
    )
