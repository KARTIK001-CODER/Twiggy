import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Dish, Restaurant
from app.services.dataset_importer import import_dataset


def test_dataset_import_json_and_idempotency(db_session: Session) -> None:
    data_dir = Path(__file__).resolve().parents[2] / "twiggy_genie_v1"

    first_report = import_dataset(db=db_session, data_dir=data_dir, fmt="json")
    assert first_report.restaurants.imported + first_report.restaurants.skipped == 120
    assert first_report.restaurants.failed == 0
    assert first_report.dishes.imported + first_report.dishes.skipped == 3000
    assert first_report.dishes.failed == 0

    assert db_session.scalar(
        select(func.count()).select_from(Restaurant).where(Restaurant.id.op("~")("^R[0-9]{3}$"))
    ) == 120
    assert db_session.scalar(
        select(func.count()).select_from(Dish).where(Dish.id.op("~")("^D[0-9]{4}$"))
    ) == 3000

    # Re-running import must skip all existing records without duplicating
    second_report = import_dataset(db=db_session, data_dir=data_dir, fmt="json")
    assert second_report.restaurants.imported == 0
    assert second_report.restaurants.skipped == 120
    assert second_report.dishes.imported == 0
    assert second_report.dishes.skipped == 3000

    assert db_session.scalar(
        select(func.count()).select_from(Restaurant).where(Restaurant.id.op("~")("^R[0-9]{3}$"))
    ) == 120
    assert db_session.scalar(
        select(func.count()).select_from(Dish).where(Dish.id.op("~")("^D[0-9]{4}$"))
    ) == 3000


def test_dataset_import_handles_invalid_and_duplicate_records(db_session: Session, tmp_path: Path) -> None:
    restaurants_data = [
        {
            "id": "R901",
            "name": "Valid Kitchen",
            "city": "Pune",
            "cuisine": "Indian",
            "description": "Fresh food",
            "lat": 18.52,
            "lng": 73.85,
            "rating": 4.2,
            "open_hours": "10:00-22:00",
            "is_open": True,
            "price_band": 2,
        },
        {
            "id": "R901",  # Duplicate in same file
            "name": "Duplicate Kitchen",
            "city": "Pune",
            "cuisine": "Indian",
            "description": "Dup",
            "lat": 18.52,
            "lng": 73.85,
            "rating": 4.2,
            "open_hours": "10:00-22:00",
            "is_open": True,
            "price_band": 2,
        },
        {
            "id": "R902",
            "name": "Invalid Price Band",
            "city": "Pune",
            "cuisine": "Indian",
            "description": "Bad",
            "lat": 18.52,
            "lng": 73.85,
            "rating": 4.2,
            "open_hours": "10:00-22:00",
            "is_open": True,
            "price_band": 99,  # Invalid: must be 1..4
        },
    ]
    dishes_data = [
        {
            "id": "D9001",
            "restaurant_id": "R901",
            "name": "Valid Dish",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 2,
            "allergens": ["gluten"],
            "price": 120,
            "prep_minutes": 15,
            "rating": 4.3,
        },
        {
            "id": "D9002",
            "restaurant_id": "R999",  # Missing parent restaurant
            "name": "Orphan Dish",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 2,
            "allergens": [],
            "price": 120,
            "prep_minutes": 15,
            "rating": 4.3,
        },
    ]

    (tmp_path / "restaurants.json").write_text(json.dumps(restaurants_data), encoding="utf-8")
    (tmp_path / "dishes.json").write_text(json.dumps(dishes_data), encoding="utf-8")

    report = import_dataset(db=db_session, data_dir=tmp_path, fmt="json")
    assert report.restaurants.imported == 1
    assert report.restaurants.skipped == 1
    assert report.restaurants.failed == 1
    assert len(report.restaurants.errors) == 1

    assert report.dishes.imported == 1
    assert report.dishes.failed == 1
    assert len(report.dishes.errors) == 1
