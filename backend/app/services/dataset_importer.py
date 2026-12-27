import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Dish, Restaurant
from app.schemas.dataset import DishImportSchema, RestaurantImportSchema


@dataclass
class EntityImportStats:
    imported: int = 0
    skipped: int = 0
    failed: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class DatasetImportReport:
    source_format: str
    restaurants: EntityImportStats = field(default_factory=EntityImportStats)
    dishes: EntityImportStats = field(default_factory=EntityImportStats)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_format": self.source_format,
            "restaurants": {
                "imported": self.restaurants.imported,
                "skipped": self.restaurants.skipped,
                "failed": self.restaurants.failed,
                "errors": self.restaurants.errors,
            },
            "dishes": {
                "imported": self.dishes.imported,
                "skipped": self.dishes.skipped,
                "failed": self.dishes.failed,
                "errors": self.dishes.errors,
            },
        }


def _load_records(path: Path, fmt: Literal["json", "csv"]) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    if fmt == "json":
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError(f"Expected a JSON array in {path}")
        return data

    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader)


def import_dataset(
    db: Session,
    data_dir: Path,
    fmt: Literal["json", "csv"] = "json",
) -> DatasetImportReport:
    """Import restaurants and dishes reproducibly from JSON or CSV without duplicating records."""
    report = DatasetImportReport(source_format=fmt)

    restaurants_path = data_dir / f"restaurants.{fmt}"
    dishes_path = data_dir / f"dishes.{fmt}"

    raw_restaurants = _load_records(restaurants_path, fmt)
    raw_dishes = _load_records(dishes_path, fmt)

    existing_restaurant_ids: set[str] = set(db.scalars(select(Restaurant.id)).all())
    seen_restaurant_ids: set[str] = set()

    for idx, raw in enumerate(raw_restaurants, start=1):
        try:
            validated = RestaurantImportSchema.model_validate(raw)
        except ValidationError as exc:
            report.restaurants.failed += 1
            report.restaurants.errors.append(
                {
                    "row": idx,
                    "id": raw.get("id") if isinstance(raw, dict) else None,
                    "reason": exc.errors(),
                }
            )
            continue

        if validated.id in seen_restaurant_ids or validated.id in existing_restaurant_ids:
            report.restaurants.skipped += 1
            seen_restaurant_ids.add(validated.id)
            continue

        db.add(Restaurant(**validated.model_dump()))
        seen_restaurant_ids.add(validated.id)
        existing_restaurant_ids.add(validated.id)
        report.restaurants.imported += 1

    db.flush()

    existing_dish_ids: set[str] = set(db.scalars(select(Dish.id)).all())
    seen_dish_ids: set[str] = set()

    for idx, raw in enumerate(raw_dishes, start=1):
        try:
            validated = DishImportSchema.model_validate(raw)
        except ValidationError as exc:
            report.dishes.failed += 1
            report.dishes.errors.append(
                {
                    "row": idx,
                    "id": raw.get("id") if isinstance(raw, dict) else None,
                    "reason": exc.errors(),
                }
            )
            continue

        if validated.restaurant_id not in existing_restaurant_ids:
            report.dishes.failed += 1
            report.dishes.errors.append(
                {
                    "row": idx,
                    "id": validated.id,
                    "reason": f"Missing parent restaurant_id: {validated.restaurant_id}",
                }
            )
            continue

        if validated.id in seen_dish_ids or validated.id in existing_dish_ids:
            report.dishes.skipped += 1
            seen_dish_ids.add(validated.id)
            continue

        db.add(Dish(**validated.model_dump()))
        seen_dish_ids.add(validated.id)
        existing_dish_ids.add(validated.id)
        report.dishes.imported += 1

    db.commit()
    return report
