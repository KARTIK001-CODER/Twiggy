from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.catalog import Dish, Restaurant
from app.models.order import OrderConfirmation
from app.services.dataset_importer import import_dataset
from app.services.safety_engine import hash_confirmation_id

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def _ensure_dataset(db: Session) -> None:
    if (db.scalar(select(func.count()).select_from(Restaurant)) or 0) >= 120:
        return
    data_dir = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"
    import_dataset(db=db, data_dir=data_dir, fmt="json")


def _get_eval_token(
    client: TestClient,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int | None = 1000,
) -> str:
    res = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert "token" in body and isinstance(body["token"], str)
    return body["token"]


def _mcp_rpc(client: TestClient, token: str, method: str, params: dict | None = None, req_id: int = 1) -> dict:
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    res = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 200, res.text
    return res.json()


def _call_tool(client: TestClient, token: str, name: str, arguments: dict | None = None) -> dict:
    rpc = _mcp_rpc(
        client,
        token,
        "tools/call",
        {"name": name, "arguments": arguments or {}},
    )
    return rpc["result"]


def test_mcp_auth_rejects_missing_invalid_and_expired_tokens(client: TestClient) -> None:
    init_payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    }

    # Missing Bearer token
    r_missing = client.post("/mcp", headers=MCP_HEADERS, json=init_payload)
    assert r_missing.status_code == 401

    # Invalid token
    r_invalid = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Authorization": "Bearer not-a-valid-jwt"},
        json=init_payload,
    )
    assert r_invalid.status_code == 401

    # Expired token
    settings = get_settings()
    expired_jwt = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "email": "expired@example.com",
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    r_expired = client.post(
        "/mcp",
        headers={**MCP_HEADERS, "Authorization": f"Bearer {expired_jwt}"},
        json=init_payload,
    )
    assert r_expired.status_code == 401


def test_mcp_discovery_and_end_to_end_eval_flow(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    _ensure_dataset(db_session)
    monkeypatch.setattr(get_settings(), "SIMULATOR_ENABLED", False)

    # 1. Generate eval token
    token = _get_eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)

    # 2. Initialize MCP & discover all 8 tools
    init_res = _mcp_rpc(
        client,
        token,
        "initialize",
        {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    )
    assert "result" in init_res

    tools_res = _mcp_rpc(client, token, "tools/list")
    tools = tools_res["result"]["tools"]
    tool_names = {t["name"] for t in tools}
    assert tool_names == {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    for t in tools:
        props = t["inputSchema"].get("properties", {})
        assert "user_id" not in props

    # 3. Search restaurants
    search = _call_tool(client, token, "search_restaurants", {"city": "Bengaluru", "is_open": True})
    assert search["isError"] is False
    assert search["structuredContent"]["total"] >= 1

    # 4. Get menu for R001
    menu = _call_tool(client, token, "get_menu", {"restaurant_id": "R001"})
    assert menu["isError"] is False
    assert menu["structuredContent"]["restaurant"]["id"] == "R001"

    # 5. Add dish D0001 to cart
    cart_add = _call_tool(client, token, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
    assert cart_add["isError"] is False
    assert cart_add["structuredContent"]["restaurant_id"] == "R001"

    # 6. View cart
    cart_view = _call_tool(client, token, "view_cart")
    assert cart_view["isError"] is False
    assert cart_view["structuredContent"]["subtotal_inr"] == 343

    # 7. Preview order
    preview = _call_tool(client, token, "preview_order")
    assert preview["isError"] is False
    conf_id = preview["structuredContent"]["confirmation_id"]

    # 8. Place order using confirmation_id
    placed = _call_tool(client, token, "place_order", {"confirmation_id": conf_id})
    assert placed["isError"] is False
    order_id = placed["structuredContent"]["id"]
    assert placed["structuredContent"]["status"] == "PLACED"

    # 9. Track order
    tracked = _call_tool(client, token, "track_order", {"order_id": order_id})
    assert tracked["isError"] is False
    assert tracked["structuredContent"]["id"] == order_id

    # 10. Cancel order
    cancelled = _call_tool(client, token, "cancel_order", {"order_id": order_id})
    assert cancelled["isError"] is False
    assert cancelled["structuredContent"]["status"] == "CANCELLED"


def test_mcp_isolation_and_safety_rejections(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    _ensure_dataset(db_session)
    monkeypatch.setattr(get_settings(), "SIMULATOR_ENABLED", False)

    token_a = _get_eval_token(client, diet="veg", allergens=["tree_nut"], city="Bengaluru", budget=500)
    token_b = _get_eval_token(client, diet="nonveg", allergens=[], city="Bengaluru", budget=5000)

    # User A safety rejections: nonveg (D0002), allergen tree_nut (D0003), invalid dish, closed restaurant
    assert _call_tool(client, token_a, "add_to_cart", {"dish_id": "D0002", "quantity": 1})["isError"] is True
    assert _call_tool(client, token_a, "add_to_cart", {"dish_id": "D0003", "quantity": 1})["isError"] is True
    assert _call_tool(client, token_a, "add_to_cart", {"dish_id": "D9999", "quantity": 1})["isError"] is True
    assert _call_tool(client, token_a, "add_to_cart", {"dish_id": "D0001", "quantity": 99})["isError"] is True

    closed_dish = db_session.scalar(
        select(Dish).join(Restaurant).where(Restaurant.is_open.is_(False)).limit(1)
    )
    assert closed_dish is not None
    assert _call_tool(client, token_b, "add_to_cart", {"dish_id": closed_dish.id, "quantity": 1})["isError"] is True

    # User A budget exceeded (D0001 x 2 = 686 > 500)
    _call_tool(client, token_a, "add_to_cart", {"dish_id": "D0001", "quantity": 2})
    assert _call_tool(client, token_a, "preview_order")["isError"] is True

    # User B adds D0001 and previews
    _call_tool(client, token_b, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
    # User A's cart does not leak into User B's cart
    assert _call_tool(client, token_b, "view_cart")["structuredContent"]["items"][0]["quantity"] == 1

    prev_b = _call_tool(client, token_b, "preview_order")
    conf_b = prev_b["structuredContent"]["confirmation_id"]

    # User A cannot use User B's confirmation_id
    assert _call_tool(client, token_a, "place_order", {"confirmation_id": conf_b})["isError"] is True

    # Concurrent placement via /mcp with User B's confirmation_id -> only 1 succeeds
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: _call_tool(client, token_b, "place_order", {"confirmation_id": conf_b}),
                range(2),
            )
        )
    success_count = sum(1 for r in results if not r["isError"])
    assert success_count == 1

    # Reused confirmation rejected
    assert _call_tool(client, token_b, "place_order", {"confirmation_id": conf_b})["isError"] is True

    # User A cannot track or cancel User B's order
    order_b_id = next(r["structuredContent"]["id"] for r in results if not r["isError"])
    assert _call_tool(client, token_a, "track_order", {"order_id": order_b_id})["isError"] is True
    assert _call_tool(client, token_a, "cancel_order", {"order_id": order_b_id})["isError"] is True

    # Expired confirmation rejected
    _call_tool(client, token_b, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
    prev_b2 = _call_tool(client, token_b, "preview_order")
    conf_b2 = prev_b2["structuredContent"]["confirmation_id"]
    row = db_session.scalar(
        select(OrderConfirmation).where(OrderConfirmation.token_hash == hash_confirmation_id(conf_b2))
    )
    assert row is not None
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    assert _call_tool(client, token_b, "place_order", {"confirmation_id": conf_b2})["isError"] is True
