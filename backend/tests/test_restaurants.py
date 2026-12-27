from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Restaurant
from app.services.dataset_importer import import_dataset
from app.services.eta import estimate_delivery_eta_minutes, haversine_km


def _ensure_dataset(db: Session) -> None:
    if (db.scalar(select(func.count()).select_from(Restaurant)) or 0) >= 120:
        return
    data_dir = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"
    import_dataset(db=db, data_dir=data_dir, fmt="json")


def _register_and_get_headers(client: TestClient, city: str = "Bengaluru") -> dict[str, str]:
    email = f"user_{uuid.uuid4()}@example.com"
    res = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123",
            "full_name": "Discovery User",
            "default_city": city,
        },
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_restaurant_city_cuisine_and_search_filters(client: TestClient, db_session: Session) -> None:
    _ensure_dataset(db_session)

    res = client.get("/api/restaurants", params={"city": "Bengaluru", "cuisine": "South Indian"})
    assert res.status_code == 200
    data = res.json()
    assert data["total"] >= 1
    assert all(r["city"] == "Bengaluru" and r["cuisine"] == "South Indian" for r in data["items"])

    search_res = client.get("/api/restaurants", params={"q": "Chaat Hub"})
    assert search_res.status_code == 200
    assert any(r["id"] == "R001" for r in search_res.json()["items"])


def test_restaurant_vegetarian_price_rating_and_open_filters(
    client: TestClient, db_session: Session
) -> None:
    _ensure_dataset(db_session)

    res = client.get(
        "/api/restaurants",
        params={
            "vegetarian": True,
            "max_price": 300,
            "min_rating": 4.2,
            "is_open": True,
            "page_size": 50,
        },
    )
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) > 0
    assert all(r["is_open"] is True and r["rating"] >= 4.2 for r in items)

    closed_res = client.get("/api/restaurants", params={"is_open": False})
    assert closed_res.status_code == 200
    assert all(r["is_open"] is False for r in closed_res.json()["items"])


def test_restaurant_eta_calculation_and_max_eta_filter(
    client: TestClient, db_session: Session
) -> None:
    _ensure_dataset(db_session)
    # R001 is at (13.04221, 77.61355) in Bengaluru
    lat, lng = 13.0400, 77.6100
    res = client.get(
        "/api/restaurants",
        params={"city": "Bengaluru", "lat": lat, "lng": lng, "max_eta": 35, "sort_by": "eta"},
    )
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) >= 1
    assert all(r["estimated_eta_minutes"] is not None and r["estimated_eta_minutes"] <= 35 for r in items)
    etas = [r["estimated_eta_minutes"] for r in items]
    assert etas == sorted(etas)

    # Verify haversine + road detour model consistency
    dist = haversine_km(13.04221, 77.61355, lat, lng)
    assert dist < 1.0
    assert estimate_delivery_eta_minutes(10, 13.04221, 77.61355, lat, lng) == 15

    # Using saved default address when lat/lng omitted
    headers = _register_and_get_headers(client)
    addr_res = client.post(
        "/api/addresses",
        headers=headers,
        json={
            "label": "Home",
            "address_line": "100 Indiranagar",
            "city": "Bengaluru",
            "lat": lat,
            "lng": lng,
            "is_default": True,
        },
    )
    assert addr_res.status_code == 201
    detail_res = client.get("/api/restaurants/R001", headers=headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["estimated_eta_minutes"] is not None
