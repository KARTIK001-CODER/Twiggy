from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import Restaurant
from app.services.dataset_importer import import_dataset


def _ensure_dataset(db: Session) -> None:
    if (db.scalar(select(func.count()).select_from(Restaurant)) or 0) >= 120:
        return
    data_dir = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"
    import_dataset(db=db, data_dir=data_dir, fmt="json")


def test_restaurant_menu_and_filters(client: TestClient, db_session: Session) -> None:
    _ensure_dataset(db_session)

    res = client.get("/api/restaurants/R001/menu", params={"veg_type": "veg", "jain_friendly": True})
    assert res.status_code == 200
    body = res.json()
    assert body["restaurant"]["id"] == "R001"
    assert len(body["items"]) > 0
    assert all(d["veg_type"] == "veg" and d["jain_friendly"] is True for d in body["items"])


def test_invalid_restaurant_returns_404(client: TestClient, db_session: Session) -> None:
    _ensure_dataset(db_session)

    res = client.get("/api/restaurants/R999/menu")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "RESTAURANT_NOT_FOUND"


def test_dish_lookup_success_and_404(client: TestClient, db_session: Session) -> None:
    _ensure_dataset(db_session)

    res = client.get("/api/dishes/D0001")
    assert res.status_code == 200
    dish = res.json()
    assert dish["id"] == "D0001"
    assert dish["restaurant_id"] == "R001"
    assert dish["price"] == 343

    not_found = client.get("/api/dishes/D9999")
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "DISH_NOT_FOUND"
