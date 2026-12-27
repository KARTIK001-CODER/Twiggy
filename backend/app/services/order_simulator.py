import asyncio
import logging
from typing import Callable
import uuid

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.repositories.order_repo import OrderRepository

logger = logging.getLogger(__name__)

ALLOWED_LIFECYCLE_TRANSITIONS: dict[str, str] = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}


def advance_order_once(
    db: Session,
    order_id: uuid.UUID,
    expected_from: str,
    target_to: str,
) -> bool:
    """Safely advance an order by one lifecycle step inside a transaction."""
    if ALLOWED_LIFECYCLE_TRANSITIONS.get(expected_from) != target_to:
        raise ValueError(f"Invalid order transition: {expected_from} -> {target_to}")

    repo = OrderRepository(db)
    order = repo.get_by_id(order_id, lock=True)
    if order is None:
        return False
    if order.status != expected_from:
        return False

    order.status = target_to
    repo.add_status_history(
        order.id,
        from_status=expected_from,
        to_status=target_to,
        note="Lifecycle simulator transition",
    )
    db.commit()
    return True


async def simulate_order_lifecycle(
    order_id: uuid.UUID,
    *,
    session_factory: Callable[[], Session] | None = None,
    step_delay_seconds: float | None = None,
) -> None:
    """Drive PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED in background."""
    settings = get_settings()
    delay = settings.SIMULATOR_STEP_DELAY_SECONDS if step_delay_seconds is None else step_delay_seconds
    factory: sessionmaker[Session] | Callable[[], Session] = session_factory or get_session_factory()

    steps = [
        ("PLACED", "ACCEPTED"),
        ("ACCEPTED", "PREPARING"),
        ("PREPARING", "OUT_FOR_DELIVERY"),
        ("OUT_FOR_DELIVERY", "DELIVERED"),
    ]

    for expected_from, target_to in steps:
        if delay > 0:
            await asyncio.sleep(delay)
        db = factory()
        try:
            advanced = advance_order_once(db, order_id, expected_from, target_to)
            if not advanced:
                break
        except Exception:
            db.rollback()
            logger.exception("Order simulator failed on order %s (%s -> %s)", order_id, expected_from, target_to)
            break
        finally:
            db.close()
