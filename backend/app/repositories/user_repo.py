from typing import Optional
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.models.user import Address, User, UserProfile


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_email(self, email: str) -> Optional[User]:
        stmt = (
            select(User)
            .options(joinedload(User.profile))
            .where(User.email == email.lower().strip())
        )
        return self.db.scalar(stmt)

    def get_by_id(self, user_id: uuid.UUID) -> Optional[User]:
        stmt = select(User).options(joinedload(User.profile)).where(User.id == user_id)
        return self.db.scalar(stmt)

    def create_user(
        self,
        email: str,
        password_hash: str,
        full_name: str,
        diet_preference: Optional[str] = None,
        allergens: Optional[list[str]] = None,
        default_city: Optional[str] = None,
        default_budget_inr: Optional[int] = None,
    ) -> User:
        user = User(
            email=email.lower().strip(),
            password_hash=password_hash,
            full_name=full_name.strip(),
        )
        profile = UserProfile(
            user=user,
            diet_preference=diet_preference,
            allergens=[a.strip().lower() for a in (allergens or []) if a.strip()],
            default_city=default_city,
            default_budget_inr=default_budget_inr,
        )
        self.db.add_all([user, profile])
        self.db.flush()
        return user

    def list_addresses(self, user_id: uuid.UUID) -> list[Address]:
        stmt = (
            select(Address)
            .where(Address.user_id == user_id)
            .order_by(Address.is_default.desc(), Address.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_address(self, user_id: uuid.UUID, address_id: uuid.UUID) -> Optional[Address]:
        stmt = select(Address).where(Address.id == address_id, Address.user_id == user_id)
        return self.db.scalar(stmt)

    def get_default_address(self, user_id: uuid.UUID) -> Optional[Address]:
        stmt = (
            select(Address)
            .where(Address.user_id == user_id)
            .order_by(Address.is_default.desc(), Address.created_at.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def create_address(
        self,
        user_id: uuid.UUID,
        label: str,
        address_line: str,
        city: str,
        lat: float,
        lng: float,
        is_default: bool = False,
    ) -> Address:
        if is_default:
            self.db.execute(
                update(Address).where(Address.user_id == user_id).values(is_default=False)
            )
        address = Address(
            user_id=user_id,
            label=label.strip(),
            address_line=address_line.strip(),
            city=city.strip(),
            lat=lat,
            lng=lng,
            is_default=is_default,
        )
        self.db.add(address)
        self.db.flush()
        return address
