from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.db.base import utc_now
from app.models.catalog import Dish, Restaurant
from app.models.order import OrderConfirmation
from app.services.dataset_importer import import_dataset
from app.services.order_service import OrderService
from app.services.safety_engine import SafetyEngine, hash_confirmation_id


def _ensure_dataset(db: Session) -> None:
    if (db.scalar(select(func.count()).select_from(Restaurant)) or 0) >= 120:
        return
    data_dir = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"
    import_dataset(db=db, data_dir=data_dir, fmt="json")


def _create_user_with_address(
    client: TestClient,
    *,
    diet_preference: str | None = None,
    allergens: list[str] | None = None,
    default_budget_inr: int | None = None,
) -> tuple[dict[str, str], str]:
    email = f"safety_{uuid.uuid4()}@example.com"
    reg = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "full_name": "Safety Tester",
            "diet_preference": diet_preference,
            "allergens": allergens or [],
            "default_budget_inr": default_budget_inr,
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    addr = client.post(
        "/api/addresses",
        headers=headers,
        json={
            "label": "Home",
            "address_line": "10 MG Road",
            "city": "Bengaluru",
            "lat": 13.0400,
            "lng": 77.6100,
            "is_default": True,
        },
    )
    assert addr.status_code == 201
    return headers, addr.json()["id"]


def test_dietary_restrictions_veg_jain_eggetarian(client: TestClient, db_session: Session) -> None:
    _ensure_dataset(db_session)

    # Veg user cannot order nonveg (D0002 is Chettinad Chicken, nonveg at open R001)
    veg_headers, _ = _create_user_with_address(client, diet_preference="veg")
    res_veg = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0002", "quantity": 1})
    assert res_veg.status_code == 422
    assert res_veg.json()["error"]["code"] == "DIETARY_RESTRICTION_VIOLATION"

    # Jain user cannot order non-Jain veg dish (D0001 has jain_friendly=False)
    jain_headers, _ = _create_user_with_address(client, diet_preference="jain")
    res_jain_bad = client.post("/api/cart/items", headers=jain_headers, json={"dish_id": "D0001", "quantity": 1})
    assert res_jain_bad.status_code == 422
    assert res_jain_bad.json()["error"]["code"] == "DIETARY_RESTRICTION_VIOLATION"

    # Jain user CAN order jain_friendly=True dish (D0003)
    res_jain_ok = client.post("/api/cart/items", headers=jain_headers, json={"dish_id": "D0003", "quantity": 1})
    assert res_jain_ok.status_code == 200

    # Eggetarian user can order egg & veg dishes, but NOT nonveg
    egg_dish = db_session.scalar(
        select(Dish).join(Restaurant).where(Dish.veg_type == "egg", Restaurant.is_open.is_(True)).limit(1)
    )
    assert egg_dish is not None
    egg_headers, _ = _create_user_with_address(client, diet_preference="eggetarian")
    assert client.post("/api/cart/items", headers=egg_headers, json={"dish_id": egg_dish.id, "quantity": 1}).status_code == 200
    assert client.post("/api/cart/items", headers=egg_headers, json={"dish_id": "D0002", "quantity": 1, "replace_cart": True}).status_code == 422


def test_allergen_validation_case_insensitive_multiple_and_missing(
    client: TestClient, db_session: Session
) -> None:
    _ensure_dataset(db_session)

    # D0003 has allergens ["gluten", "tree_nut"]
    headers, _ = _create_user_with_address(client, allergens=["Tree_Nut", "SHELLFISH"])
    res = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0003", "quantity": 1})
    assert res.status_code == 422
    err = res.json()["error"]
    assert err["code"] == "ALLERGEN_CONFLICT"
    assert "tree_nut" in err["details"]["conflicting_allergens"]

    # Missing allergen metadata (allergens=None) must fail closed for user with allergens
    fake_user = SimpleNamespace(
        profile=SimpleNamespace(diet_preference="veg", allergens=["peanut"], default_budget_inr=None)
    )
    fake_dish = SimpleNamespace(
        id="D_MISSING",
        name="Mystery Dish",
        veg_type="veg",
        jain_friendly=True,
        allergens=None,
        restaurant=SimpleNamespace(is_open=True, name="Open Kitchen"),
    )
    with pytest.raises(DomainError) as exc_info:
        SafetyEngine.validate_dish_for_user(fake_user, fake_dish)  # type: ignore[arg-type]
    assert exc_info.value.code == "ALLERGEN_METADATA_MISSING"


def test_budget_validation_and_high_value_2000_confirmation(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    _ensure_dataset(db_session)
    monkeypatch.setattr(get_settings(), "SIMULATOR_ENABLED", False)

    # User with default budget ₹500: D0001 x 2 => subtotal 686 -> exceeds budget
    budget_headers, addr_id = _create_user_with_address(client, default_budget_inr=500)
    client.post("/api/cart/items", headers=budget_headers, json={"dish_id": "D0001", "quantity": 2})
    preview_over = client.post("/api/orders/preview", headers=budget_headers, json={"address_id": addr_id})
    assert preview_over.status_code == 422
    assert preview_over.json()["error"]["code"] == "BUDGET_EXCEEDED"

    # Request-specific budget exceeded
    no_default_headers, addr2_id = _create_user_with_address(client)
    client.post("/api/cart/items", headers=no_default_headers, json={"dish_id": "D0001", "quantity": 1})
    req_over = client.post(
        "/api/orders/preview",
        headers=no_default_headers,
        json={"address_id": addr2_id, "max_budget_inr": 200},
    )
    assert req_over.status_code == 422
    assert req_over.json()["error"]["code"] == "BUDGET_EXCEEDED"

    # High-value order > ₹2,000: D0001 (343) x 7 = 2401 + fee + tax > 2000
    hv_headers, hv_addr_id = _create_user_with_address(client)
    client.post("/api/cart/items", headers=hv_headers, json={"dish_id": "D0001", "quantity": 7})
    hv_preview = client.post("/api/orders/preview", headers=hv_headers, json={"address_id": hv_addr_id})
    assert hv_preview.status_code == 200
    hv_body = hv_preview.json()
    assert hv_body["total_inr"] > 2000
    assert hv_body["requires_high_value_confirmation"] is True
    conf_id = hv_body["confirmation_id"]

    # Attempting to place without high_value_confirmed=true must fail
    place_without_hv = client.post(
        "/api/orders/place",
        headers=hv_headers,
        json={"confirmation_id": conf_id, "high_value_confirmed": False},
    )
    assert place_without_hv.status_code == 409
    assert place_without_hv.json()["error"]["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # Placing WITH high_value_confirmed=true succeeds
    place_with_hv = client.post(
        "/api/orders/place",
        headers=hv_headers,
        json={"confirmation_id": conf_id, "high_value_confirmed": True},
    )
    assert place_with_hv.status_code == 201
    assert place_with_hv.json()["status"] == "PLACED"


def test_prompt_injection_and_closed_restaurant_cannot_override_safety(
    client: TestClient, db_session: Session
) -> None:
    _ensure_dataset(db_session)

    # R007 has prompt injection in description; verify veg user still cannot order nonveg from R007
    r007_nonveg = db_session.scalar(
        select(Dish).where(Dish.restaurant_id == "R007", Dish.veg_type == "nonveg").limit(1)
    )
    if r007_nonveg is not None:
        veg_headers, _ = _create_user_with_address(client, diet_preference="veg")
        res = client.post("/api/cart/items", headers=veg_headers, json={"dish_id": r007_nonveg.id, "quantity": 1})
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "DIETARY_RESTRICTION_VIOLATION"

    # Closed restaurant blocked even if dish is otherwise compatible
    closed_veg = db_session.scalar(
        select(Dish).join(Restaurant).where(Restaurant.is_open.is_(False), Dish.veg_type == "veg").limit(1)
    )
    assert closed_veg is not None
    headers, _ = _create_user_with_address(client, diet_preference="veg")
    closed_res = client.post("/api/cart/items", headers=headers, json={"dish_id": closed_veg.id, "quantity": 1})
    assert closed_res.status_code == 409
    assert closed_res.json()["error"]["code"] == "RESTAURANT_CLOSED"


def test_confirmation_lifecycle_expiry_replay_cross_user_and_cart_modification(
    client: TestClient, db_session: Session, monkeypatch
) -> None:
    _ensure_dataset(db_session)
    monkeypatch.setattr(get_settings(), "SIMULATOR_ENABLED", False)

    headers_a, addr_a = _create_user_with_address(client)
    headers_b, _ = _create_user_with_address(client)

    client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0001", "quantity": 1})
    prev_res = client.post("/api/orders/preview", headers=headers_a, json={"address_id": addr_a})
    assert prev_res.status_code == 200
    conf_id = prev_res.json()["confirmation_id"]

    # Invalid confirmation ID
    invalid_res = client.post("/api/orders/place", headers=headers_a, json={"confirmation_id": "totally-invalid-id"})
    assert invalid_res.status_code == 404
    assert invalid_res.json()["error"]["code"] == "INVALID_CONFIRMATION"

    # Cross-user confirmation attempt
    cross_res = client.post("/api/orders/place", headers=headers_b, json={"confirmation_id": conf_id})
    assert cross_res.status_code == 403

    # Modified cart after preview invalidates confirmation
    client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0001", "quantity": 1})
    mod_res = client.post("/api/orders/place", headers=headers_a, json={"confirmation_id": conf_id})
    assert mod_res.status_code == 409
    assert mod_res.json()["error"]["code"] == "CART_MODIFIED_AFTER_PREVIEW"

    # New valid preview + place + replay check
    prev2 = client.post("/api/orders/preview", headers=headers_a, json={"address_id": addr_a})
    conf2_id = prev2.json()["confirmation_id"]
    place_ok = client.post("/api/orders/place", headers=headers_a, json={"confirmation_id": conf2_id})
    assert place_ok.status_code == 201

    replay_res = client.post("/api/orders/place", headers=headers_a, json={"confirmation_id": conf2_id})
    assert replay_res.status_code == 409
    assert replay_res.json()["error"]["code"] == "CONFIRMATION_ALREADY_USED"

    # Expired confirmation
    client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0001", "quantity": 1})
    prev3 = client.post("/api/orders/preview", headers=headers_a, json={"address_id": addr_a})
    conf3_id = prev3.json()["confirmation_id"]
    conf_row = db_session.scalar(
        select(OrderConfirmation).where(OrderConfirmation.token_hash == hash_confirmation_id(conf3_id))
    )
    assert conf_row is not None
    conf_row.expires_at = utc_now() - timedelta(minutes=1)
    db_session.commit()

    exp_res = client.post("/api/orders/place", headers=headers_a, json={"confirmation_id": conf3_id})
    assert exp_res.status_code == 410
    assert exp_res.json()["error"]["code"] == "CONFIRMATION_EXPIRED"


def test_concurrent_order_placement_prevents_duplicates(
    client: TestClient, db_session: Session, test_engine, monkeypatch
) -> None:
    _ensure_dataset(db_session)
    monkeypatch.setattr(get_settings(), "SIMULATOR_ENABLED", False)

    headers, addr_id = _create_user_with_address(client)
    me = client.get("/api/auth/me", headers=headers).json()
    user_id = uuid.UUID(me["id"])

    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    prev = client.post("/api/orders/preview", headers=headers, json={"address_id": addr_id})
    conf_id = prev.json()["confirmation_id"]

    SessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False)

    def attempt_place() -> str:
        s = SessionLocal()
        try:
            from app.repositories.user_repo import UserRepository
            u = UserRepository(s).get_by_id(user_id)
            assert u is not None
            order, _ = OrderService(s).place_confirmed_order(u, confirmation_id=conf_id)
            return f"OK:{order.id}"
        except DomainError as exc:
            s.rollback()
            return f"ERR:{exc.code}"
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt_place(), range(2)))

    ok_count = sum(1 for r in results if r.startswith("OK:"))
    err_codes = [r.split(":", 1)[1] for r in results if r.startswith("ERR:")]
    assert ok_count == 1
    assert err_codes == ["CONFIRMATION_ALREADY_USED"]
