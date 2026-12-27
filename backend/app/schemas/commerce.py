from datetime import datetime
from typing import Any, Literal, Optional
import uuid

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=150)
    diet_preference: Optional[Literal["veg", "egg", "eggetarian", "nonveg", "jain"]] = None
    allergens: list[str] = Field(default_factory=list)
    default_city: Optional[str] = Field(default=None, max_length=100)
    default_budget_inr: Optional[int] = Field(default=None, ge=0)


class LoginRequest(BaseModel):
    email: str
    password: str


class UserProfileResponse(BaseModel):
    diet_preference: Optional[str] = None
    allergens: list[str] = Field(default_factory=list)
    default_city: Optional[str] = None
    default_budget_inr: Optional[int] = None


class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    diet_preference: Optional[Literal["veg", "egg", "eggetarian", "nonveg", "jain"]] = None
    allergens: Optional[list[str]] = None
    default_city: Optional[str] = Field(default=None, max_length=100)
    default_budget_inr: Optional[int] = Field(default=None, ge=0)


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    profile: Optional[UserProfileResponse] = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class AddressCreateRequest(BaseModel):
    label: str = Field(min_length=1, max_length=50)
    address_line: str = Field(min_length=1, max_length=500)
    city: str = Field(min_length=1, max_length=100)
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    is_default: bool = False


class AddressResponse(BaseModel):
    id: uuid.UUID
    label: str
    address_line: str
    city: str
    lat: float
    lng: float
    is_default: bool


class RestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    estimated_eta_minutes: Optional[int] = None


class PaginatedRestaurantsResponse(BaseModel):
    items: list[RestaurantResponse]
    total: int
    page: int
    page_size: int


class DishResponse(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    restaurant_is_open: Optional[bool] = None


class PaginatedMenuResponse(BaseModel):
    restaurant: RestaurantResponse
    items: list[DishResponse]
    total: int
    page: int
    page_size: int


class AddToCartRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(ge=1, le=20)
    replace_cart: bool = False


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=0, le=20)


class CartItemResponse(BaseModel):
    id: uuid.UUID
    dish_id: str
    dish_name: str
    unit_price_inr: int
    quantity: int
    line_total_inr: int
    prep_minutes: int


class CartResponse(BaseModel):
    id: Optional[uuid.UUID] = None
    restaurant_id: Optional[str] = None
    restaurant_name: Optional[str] = None
    restaurant_is_open: Optional[bool] = None
    items: list[CartItemResponse]
    subtotal_inr: int
    delivery_fee_inr: int
    tax_inr: int
    total_inr: int


class PlaceOrderRequest(BaseModel):
    address_id: Optional[uuid.UUID] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class OrderPreviewRequest(BaseModel):
    address_id: Optional[uuid.UUID] = None
    max_budget_inr: Optional[int] = Field(default=None, ge=0)


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    address_id: uuid.UUID
    delivery_address: dict[str, Any]
    items: list[CartItemResponse]
    subtotal_inr: int
    delivery_fee_inr: int
    tax_inr: int
    total_inr: int
    estimated_eta_minutes: int
    requires_high_value_confirmation: bool
    high_value_threshold_inr: int
    warnings: list[str] = Field(default_factory=list)


class PlaceConfirmedOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=255)
    high_value_confirmed: bool = False
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=100)
    budget: Optional[int] = Field(default=None, ge=0)


class EvalTokenResponse(BaseModel):
    token: str


class OrderItemResponse(BaseModel):
    id: uuid.UUID
    dish_id: str
    dish_name_snapshot: str
    unit_price_inr: int
    quantity: int
    line_total_inr: int


class OrderStatusHistoryResponse(BaseModel):
    from_status: Optional[str] = None
    to_status: str
    note: Optional[str] = None
    changed_at: datetime


class OrderResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    restaurant_id: str
    restaurant_name: Optional[str] = None
    address_id: Optional[uuid.UUID] = None
    delivery_address_snapshot: Optional[dict[str, Any]] = None
    status: str
    subtotal_inr: int
    delivery_fee_inr: int
    tax_inr: int
    total_inr: int
    estimated_eta_minutes: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemResponse]
    status_history: list[OrderStatusHistoryResponse]


class PaginatedOrdersResponse(BaseModel):
    items: list[OrderResponse]
    total: int
    page: int
    page_size: int
