from typing import Optional
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.order import Order
from app.models.user import User
from app.schemas.commerce import (
    CartItemResponse,
    OrderItemResponse,
    OrderPreviewRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderStatusHistoryResponse,
    PaginatedOrdersResponse,
    PlaceConfirmedOrderRequest,
    PlaceOrderRequest,
)
from app.services.order_service import OrderService
from app.services.order_simulator import simulate_order_lifecycle

router = APIRouter(prefix="/orders", tags=["orders"])


def _to_order_response(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else None,
        address_id=order.address_id,
        delivery_address_snapshot=order.delivery_address_snapshot,
        status=order.status,
        subtotal_inr=order.subtotal_inr,
        delivery_fee_inr=order.delivery_fee_inr,
        tax_inr=order.tax_inr,
        total_inr=order.total_inr,
        estimated_eta_minutes=order.estimated_eta_minutes,
        created_at=order.created_at,
        updated_at=order.updated_at,
        items=[
            OrderItemResponse(
                id=i.id,
                dish_id=i.dish_id,
                dish_name_snapshot=i.dish_name_snapshot,
                unit_price_inr=i.unit_price_inr,
                quantity=i.quantity,
                line_total_inr=i.line_total_inr,
            )
            for i in order.items
        ],
        status_history=[
            OrderStatusHistoryResponse(
                from_status=h.from_status,
                to_status=h.to_status,
                note=h.note,
                changed_at=h.changed_at,
            )
            for h in order.status_history
        ],
    )


@router.post("/preview", response_model=OrderPreviewResponse, status_code=status.HTTP_200_OK)
def preview_order(
    payload: OrderPreviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewResponse:
    preview = OrderService(db).preview_order(
        current_user,
        address_id=payload.address_id,
        max_budget_inr=payload.max_budget_inr,
    )
    totals = preview["totals"]
    return OrderPreviewResponse(
        confirmation_id=preview["confirmation_id"],
        expires_at=preview["expires_at"],
        restaurant_id=preview["restaurant_id"],
        restaurant_name=preview["restaurant_name"],
        address_id=preview["address_id"],
        delivery_address=preview["delivery_address"],
        items=[
            CartItemResponse(
                id=i.id,
                dish_id=i.dish_id,
                dish_name=i.dish_name,
                unit_price_inr=i.unit_price_inr,
                quantity=i.quantity,
                line_total_inr=i.line_total_inr,
                prep_minutes=i.prep_minutes,
            )
            for i in totals.items
        ],
        subtotal_inr=totals.subtotal_inr,
        delivery_fee_inr=totals.delivery_fee_inr,
        tax_inr=totals.tax_inr,
        total_inr=totals.total_inr,
        estimated_eta_minutes=preview["estimated_eta_minutes"],
        requires_high_value_confirmation=preview["requires_high_value_confirmation"],
        high_value_threshold_inr=preview["high_value_threshold_inr"],
        warnings=preview["warnings"],
    )


@router.post("/place", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_confirmed_order(
    payload: PlaceConfirmedOrderRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    idempotency_key_header: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    effective_key = idempotency_key_header or payload.idempotency_key
    order, created = OrderService(db).place_confirmed_order(
        current_user,
        confirmation_id=payload.confirmation_id,
        high_value_confirmed=payload.high_value_confirmed,
        idempotency_key=effective_key,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    else:
        settings = get_settings()
        if settings.SIMULATOR_ENABLED:
            background_tasks.add_task(simulate_order_lifecycle, order.id)

    return _to_order_response(order)


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: PlaceOrderRequest,
    background_tasks: BackgroundTasks,
    response: Response,
    idempotency_key_header: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    effective_key = idempotency_key_header or payload.idempotency_key
    order, created = OrderService(db).place_order(
        current_user,
        address_id=payload.address_id,
        idempotency_key=effective_key,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    else:
        settings = get_settings()
        if settings.SIMULATOR_ENABLED:
            background_tasks.add_task(simulate_order_lifecycle, order.id)

    return _to_order_response(order)


@router.get("", response_model=PaginatedOrdersResponse)
def list_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedOrdersResponse:
    orders, total = OrderService(db).list_orders(current_user, page=page, page_size=page_size)
    return PaginatedOrdersResponse(
        items=[_to_order_response(o) for o in orders],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    order = OrderService(db).get_order(current_user, order_id)
    return _to_order_response(order)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderResponse:
    order = OrderService(db).cancel_order(current_user, order_id)
    return _to_order_response(order)
