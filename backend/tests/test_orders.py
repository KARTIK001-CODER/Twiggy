import asyncio
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.catalog import Restaurant
from app.services.dataset_importer import import_dataset
from app.services.order_simulator import advance_order_once, simulate_order_lifecycle


def _ensure_dataset(db: Session) -> None:
    if (db.scalar(select(func.count()).select_from(Restaurant)) or 0) >= 120:
        return
    data_dir = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"
    import_dataset(db=db, data_dir=data_dir, fmt="json")


def _setup_user_with_address_and_cart(client: TestClient) -> tuple[dict[str, str], str]:
    email = f"order_{uuid.uuid4()}@example.com"
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword123", "full_name": "Order Tester"},
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    addr = client.post(
        "/api/addresses",
        headers=headers,
        json={
            "label": "Home",
            "address_line": "42 Residency Road",
            "city": "Bengaluru",
            "lat": 13.0400,
            "lng": 77.6100,
            "is_default": True,
        },
    )
    assert addr.status_code == 201
    address_id = addr.json()["id"]

    cart = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 2})
    assert cart.status_code == 200
    return headers, address_id


def test_order_creation_idempotency_history_and_ownership(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    _ensure_dataset(db_session)
    monkeypatch.setattr(get_settings(), "SIMULATOR_ENABLED", False)

    headers_a, address_id = _setup_user_with_address_and_cart(client)
    headers_b, _ = _setup_user_with_address_and_cart(client)

    idem_key = str(uuid.uuid4())
    res1 = client.post(
        "/api/orders",
        headers={**headers_a, "Idempotency-Key": idem_key},
        json={"address_id": address_id},
    )
    assert res1.status_code == 201
    order = res1.json()
    assert order["status"] == "PLACED"
    assert order["total_inr"] == 686 + 30 + round(686 * 0.05)
    assert order["delivery_address_snapshot"]["city"] == "Bengaluru"
    assert order["items"][0]["dish_name_snapshot"] == "Mysore Masala Dosa"
    assert len(order["status_history"]) == 1

    # Duplicate request with same Idempotency-Key returns same order without duplicating
    res2 = client.post(
        "/api/orders",
        headers={**headers_a, "Idempotency-Key": idem_key},
        json={"address_id": address_id},
    )
    assert res2.status_code == 200
    assert res2.json()["id"] == order["id"]

    # Order history for User A
    list_res = client.get("/api/orders", headers=headers_a)
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    # Cross-user ownership check
    forbidden = client.get(f"/api/orders/{order['id']}", headers=headers_b)
    assert forbidden.status_code == 403


def test_order_cancellation_and_invalid_cancellation(
    client: TestClient, db_session: Session, test_engine, monkeypatch
) -> None:
    _ensure_dataset(db_session)
    monkeypatch.setattr(get_settings(), "SIMULATOR_ENABLED", False)

    headers, address_id = _setup_user_with_address_and_cart(client)
    order_res = client.post("/api/orders", headers=headers, json={"address_id": address_id})
    order_id = uuid.UUID(order_res.json()["id"])

    # Cancel while PLACED -> succeeds
    cancel_res = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "CANCELLED"

    # Place another order and advance to PREPARING -> cancellation rejected
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    order2_res = client.post("/api/orders", headers=headers, json={"address_id": address_id})
    order2_id = uuid.UUID(order2_res.json()["id"])

    SessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False)
    s = SessionLocal()
    try:
        assert advance_order_once(s, order2_id, "PLACED", "ACCEPTED") is True
        assert advance_order_once(s, order2_id, "ACCEPTED", "PREPARING") is True
    finally:
        s.close()

    invalid_cancel = client.post(f"/api/orders/{order2_id}/cancel", headers=headers)
    assert invalid_cancel.status_code == 409
    assert invalid_cancel.json()["error"]["code"] == "ORDER_NOT_CANCELLABLE"


def test_order_simulator_drives_full_lifecycle(
    client: TestClient, db_session: Session, test_engine, monkeypatch
) -> None:
    _ensure_dataset(db_session)
    monkeypatch.setattr(get_settings(), "SIMULATOR_ENABLED", False)

    headers, address_id = _setup_user_with_address_and_cart(client)
    order_res = client.post("/api/orders", headers=headers, json={"address_id": address_id})
    order_id = uuid.UUID(order_res.json()["id"])

    SessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False)
    asyncio.run(
        simulate_order_lifecycle(
            order_id,
            session_factory=SessionLocal,
            step_delay_seconds=0.01,
        )
    )

    final_res = client.get(f"/api/orders/{order_id}", headers=headers)
    assert final_res.status_code == 200
    body = final_res.json()
    assert body["status"] == "DELIVERED"
    statuses = [h["to_status"] for h in body["status_history"]]
    assert statuses == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
