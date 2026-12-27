from fastapi import status
from sqlalchemy.orm import Session

from app.core.exceptions import DomainError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import Address, User
from app.repositories.user_repo import UserRepository


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)

    def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        diet_preference: str | None = None,
        allergens: list[str] | None = None,
        default_city: str | None = None,
        default_budget_inr: int | None = None,
    ) -> tuple[User, str]:
        existing = self.users.get_by_email(email)
        if existing is not None:
            raise DomainError(
                status_code=status.HTTP_409_CONFLICT,
                code="EMAIL_ALREADY_EXISTS",
                message="An account with this email already exists.",
            )

        user = self.users.create_user(
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
            diet_preference=diet_preference,
            allergens=allergens,
            default_city=default_city,
            default_budget_inr=default_budget_inr,
        )
        self.db.commit()
        self.db.refresh(user)
        token = create_access_token(user.id, user.email)
        return user, token

    def update_profile(
        self,
        user: User,
        *,
        full_name: str | None = None,
        diet_preference: str | None = None,
        allergens: list[str] | None = None,
        default_city: str | None = None,
        default_budget_inr: int | None = None,
    ) -> User:
        if full_name is not None:
            user.full_name = full_name.strip()
        if user.profile is not None:
            if diet_preference is not None:
                user.profile.diet_preference = diet_preference
            if allergens is not None:
                user.profile.allergens = [a.strip().lower() for a in allergens if a.strip()]
            if default_city is not None:
                user.profile.default_city = default_city.strip() or None
            if default_budget_inr is not None:
                user.profile.default_budget_inr = default_budget_inr
        self.db.commit()
        self.db.refresh(user)
        return user

    def login(self, *, email: str, password: str) -> tuple[User, str]:
        user = self.users.get_by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            raise DomainError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="INVALID_CREDENTIALS",
                message="Invalid email or password.",
            )
        if not user.is_active:
            raise DomainError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="USER_INACTIVE",
                message="User account is inactive.",
            )
        token = create_access_token(user.id, user.email)
        return user, token

    def update_profile(
        self,
        user: User,
        *,
        full_name: str | None = None,
        diet_preference: str | None = None,
        allergens: list[str] | None = None,
        default_city: str | None = None,
        default_budget_inr: int | None = None,
    ) -> User:
        if full_name is not None:
            user.full_name = full_name.strip()
        if user.profile is not None:
            if diet_preference is not None:
                user.profile.diet_preference = diet_preference
            if allergens is not None:
                user.profile.allergens = [a.strip().lower() for a in allergens if a.strip()]
            if default_city is not None:
                user.profile.default_city = default_city.strip() or None
            if default_budget_inr is not None:
                user.profile.default_budget_inr = default_budget_inr
        self.db.commit()
        self.db.refresh(user)
        return user

    def list_addresses(self, user: User) -> list[Address]:
        return self.users.list_addresses(user.id)

    def add_address(
        self,
        user: User,
        *,
        label: str,
        address_line: str,
        city: str,
        lat: float,
        lng: float,
        is_default: bool = False,
    ) -> Address:
        address = self.users.create_address(
            user_id=user.id,
            label=label,
            address_line=address_line,
            city=city,
            lat=lat,
            lng=lng,
            is_default=is_default,
        )
        self.db.commit()
        self.db.refresh(address)
        return address
