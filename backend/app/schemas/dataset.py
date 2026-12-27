from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class RestaurantImportSchema(BaseModel):
    """Strict validation schema for supplied restaurant records (JSON or CSV)."""

    id: str = Field(min_length=1, max_length=16)
    name: str = Field(min_length=1, max_length=255)
    city: str = Field(min_length=1, max_length=100)
    cuisine: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    rating: float = Field(ge=0.0, le=5.0)
    open_hours: str = Field(min_length=1, max_length=32)
    is_open: bool
    price_band: int = Field(ge=1, le=4)

    @field_validator("is_open", mode="before")
    @classmethod
    def parse_bool(cls, v: Any) -> bool:
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            lowered = v.strip().lower()
            if lowered == "true":
                return True
            if lowered == "false":
                return False
        raise ValueError(f"Invalid boolean value for is_open: {v!r}")


class DishImportSchema(BaseModel):
    """Strict validation schema for supplied dish records (JSON or CSV)."""

    id: str = Field(min_length=1, max_length=16)
    restaurant_id: str = Field(min_length=1, max_length=16)
    name: str = Field(min_length=1, max_length=255)
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[str] = Field(default_factory=list)
    price: int = Field(ge=0)
    prep_minutes: int = Field(ge=0)
    rating: float = Field(ge=0.0, le=5.0)

    @field_validator("jain_friendly", mode="before")
    @classmethod
    def parse_jain_bool(cls, v: Any) -> bool:
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            lowered = v.strip().lower()
            if lowered == "true":
                return True
            if lowered == "false":
                return False
        raise ValueError(f"Invalid boolean value for jain_friendly: {v!r}")

    @field_validator("allergens", mode="before")
    @classmethod
    def parse_allergens(cls, v: Any) -> list[str]:
        if v is None or v == "":
            return []
        if isinstance(v, list):
            return [str(item).strip() for item in v if str(item).strip()]
        if isinstance(v, str):
            return [part.strip() for part in v.split(";") if part.strip()]
        raise ValueError(f"Invalid allergens format: {v!r}")
