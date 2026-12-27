from typing import Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.order import Order, OrderConfirmation, OrderStatusHistory


class OrderRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_idempotency_key(self, user_id: uuid.UUID, idempotency_key: str) -> Optional[Order]:
        stmt = (
            select(Order)
            .options(
                joinedload(Order.items),
                joinedload(Order.status_history),
                joinedload(Order.restaurant),
            )
            .where(Order.user_id == user_id, Order.idempotency_key == idempotency_key)
        )
        return self.db.scalar(stmt)

    def get_by_id(self, order_id: uuid.UUID, *, lock: bool = False) -> Optional[Order]:
        stmt = (
            select(Order)
            .options(
                joinedload(Order.items),
                joinedload(Order.status_history),
                joinedload(Order.restaurant),
            )
            .where(Order.id == order_id)
        )
        if lock:
            stmt = stmt.with_for_update(of=Order)
        return self.db.scalar(stmt)

    def list_user_orders(
        self,
        user_id: uuid.UUID,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Order], int]:
        count_stmt = select(func.count()).select_from(Order).where(Order.user_id == user_id)
        total = int(self.db.scalar(count_stmt) or 0)

        offset = (page - 1) * page_size
        stmt = (
            select(Order)
            .options(
                joinedload(Order.items),
                joinedload(Order.status_history),
                joinedload(Order.restaurant),
            )
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        orders = list(self.db.scalars(stmt).unique().all())
        return orders, total

    def get_confirmation_by_token_hash(
        self, token_hash: str, *, lock: bool = False
    ) -> Optional[OrderConfirmation]:
        stmt = select(OrderConfirmation).where(OrderConfirmation.token_hash == token_hash)
        if lock:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def add_status_history(
        self,
        order_id: uuid.UUID,
        from_status: Optional[str],
        to_status: str,
        note: Optional[str] = None,
    ) -> OrderStatusHistory:
        entry = OrderStatusHistory(
            order_id=order_id,
            from_status=from_status,
            to_status=to_status,
            note=note,
        )
        self.db.add(entry)
        return entry
