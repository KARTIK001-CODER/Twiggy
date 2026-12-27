from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Dish, Restaurant
from app.services.dataset_importer import import_dataset


def _ensure_dataset(db: Session) -> None:
    if (db.scalar(select(func.count()).select_from(Restaurant)) or 0) >= 120:
        return
    data_dir = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"
    import_dataset(db=db, data_dir=data_dir, fmt="json")


def _auth_headers(client: TestClient) -> dict[str, str]:
    email = f"cart_{uuid.uuid4()}@example.com"
    res = client.post(
        "/api/auth/register",
        json={"email": email, "password": "StrongPassword123", "full_name": "Cart Tester"},
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_cart_requires_auth(client: TestClient) -> None:
    assert client.get("/api/cart").status_code == 401


def test_cart_crud_and_server_side_pricing(client: TestClient, db_session: Session) -> None:
    _ensure_dataset(db_session)
    headers = _auth_headers(client)

    # Add D0001 (price 343) x 2
    add_res = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 2})
    assert add_res.status_code == 200
    cart = add_res.json()
    assert cart["restaurant_id"] == "R001"
    assert cart["subtotal_inr"] == 686
    assert cart["delivery_fee_inr"] == 30
    assert cart["tax_inr"] == round(686 * 0.05)
    assert cart["total_inr"] == 686 + 30 + round(686 * 0.05)
    item_id = cart["items"][0]["id"]

    # Update quantity to 3
    patch_res = client.patch(f"/api/cart/items/{item_id}", headers=headers, json={"quantity": 3})
    assert patch_res.status_code == 200
    assert patch_res.json()["subtotal_inr"] == 343 * 3

    # Delete item
    del_res = client.delete(f"/api/cart/items/{item_id}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["items"] == []
    assert del_res.json()["total_inr"] == 0

    # Add again and clear cart
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    clear_res = client.delete("/api/cart", headers=headers)
    assert clear_res.status_code == 200
    assert clear_res.json()["items"] == []


def test_cart_cross_user_isolation_and_single_restaurant_rule(
    client: TestClient, db_session: Session
) -> None:
    _ensure_dataset(db_session)
    headers_a = _auth_headers(client)
    headers_b = _auth_headers(client)

    res_a = client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0001", "quantity": 1})
    item_a_id = res_a.json()["items"][0]["id"]

    # User B has empty cart and cannot modify User A's cart item
    assert client.get("/api/cart", headers=headers_b).json()["items"] == []
    assert client.patch(f"/api/cart/items/{item_a_id}", headers=headers_b, json={"quantity": 5}).status_code == 404

    # Mixing restaurants in User A's cart is rejected unless replace_cart=True
    r2_dish = db_session.scalar(
        select(Dish).join(Restaurant).where(Dish.restaurant_id != "R001", Restaurant.is_open.is_(True)).limit(1)
    )
    assert r2_dish is not None
    mismatch = client.post("/api/cart/items", headers=headers_a, json={"dish_id": r2_dish.id, "quantity": 1})
    assert mismatch.status_code == 409
    assert mismatch.json()["error"]["code"] == "CART_RESTAURANT_MISMATCH"

    replaced = client.post(
        "/api/cart/items",
        headers=headers_a,
        json={"dish_id": r2_dish.id, "quantity": 1, "replace_cart": True},
    )
    assert replaced.status_code == 200
    assert replaced.json()["restaurant_id"] == r2_dish.restaurant_id


def test_cart_rejects_closed_restaurant(client: TestClient, db_session: Session) -> None:
    _ensure_dataset(db_session)
    headers = _auth_headers(client)

    closed_dish = db_session.scalar(
        select(Dish).join(Restaurant).where(Restaurant.is_open.is_(False)).limit(1)
    )
    assert closed_dish is not None
    res = client.post("/api/cart/items", headers=headers, json={"dish_id": closed_dish.id, "quantity": 1})
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "RESTAURANT_CLOSED"
