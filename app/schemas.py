"""Pydantic request and response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import ListingCategory, OrderStatus, PaymentMethod, UserRole

MIN_PASSWORD_LENGTH = 8
MAX_LISTING_PRICE = 1_000_000.0
SHIPPING_FLAT_FEE = 5.0
FREE_SHIPPING_THRESHOLD = 200.0


class UserCreate(BaseModel):
    """Payload for registering a new member."""

    email: str
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)
    campus_id: str = Field(min_length=2, max_length=32)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("A valid email address is required")
        return value

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Username may only contain letters, digits, '-' and '_'")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value) < MIN_PASSWORD_LENGTH:
            raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
        if value.isdigit() or value.isalpha():
            raise ValueError("Password must mix letters and digits")
        return value


class LoginRequest(BaseModel):
    """Credentials submitted to the token endpoint."""

    username: str
    password: str


class TokenResponse(BaseModel):
    """Issued access token."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserRead"


class UserRead(BaseModel):
    """Public representation of a member."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    username: str
    full_name: str
    role: UserRole
    campus_id: str
    credit_balance: float
    is_active: bool
    created_at: datetime


class ListingCreate(BaseModel):
    """Payload for publishing a listing."""

    title: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=4000)
    price: float = Field(ge=0, le=MAX_LISTING_PRICE)
    category: ListingCategory
    condition: str = Field(default="good", max_length=32)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 3:
            raise ValueError("Title must be at least 3 characters after trimming")
        return cleaned


class ListingUpdate(BaseModel):
    """Partial update for a listing."""

    title: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    price: float | None = Field(default=None, ge=0, le=MAX_LISTING_PRICE)
    category: ListingCategory | None = None
    condition: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None


class ListingRead(BaseModel):
    """Listing details returned to clients."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    price: float
    category: ListingCategory
    condition: str
    is_active: bool
    view_count: int
    seller_id: int
    created_at: datetime


class OrderItemCreate(BaseModel):
    """A single line requested in a checkout."""

    listing_id: int
    quantity: int = Field(default=1, ge=1, le=100)


class OrderCreate(BaseModel):
    """Checkout payload."""

    items: list[OrderItemCreate] = Field(min_length=1)
    payment_method: PaymentMethod = PaymentMethod.CAMPUS_CARD
    shipping_address: str = Field(default="", max_length=255)

    @field_validator("items")
    @classmethod
    def validate_items(cls, value: list[OrderItemCreate]) -> list[OrderItemCreate]:
        seen: set[int] = set()
        for item in value:
            if item.listing_id in seen:
                raise ValueError("Duplicate listing in order")
            seen.add(item.listing_id)
        return value


class OrderItemRead(BaseModel):
    """Line item stored on an order."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    listing_id: int
    quantity: int
    unit_price: float
    line_total: float


class OrderRead(BaseModel):
    """Order details returned to clients."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: str
    buyer_id: int
    status: OrderStatus
    payment_method: PaymentMethod
    subtotal: float
    shipping_fee: float
    total: float
    shipping_address: str
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemRead]


class ReviewCreate(BaseModel):
    """Payload for leaving a review."""

    listing_id: int
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=2000)


class ReviewRead(BaseModel):
    """Review details returned to clients."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    listing_id: int
    reviewer_id: int
    rating: int
    comment: str
    created_at: datetime


class OrderStatusUpdate(BaseModel):
    """Status transition requested on an order."""

    status: OrderStatus


class PaginatedListings(BaseModel):
    """Page of listings with pagination metadata."""

    items: list[ListingRead]
    total: int
    page: int
    page_size: int
    pages: int


TokenResponse.model_rebuild()
