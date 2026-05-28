from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.event import EventStatus, EventType


class CreateEventRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    event_type: EventType
    category_code: str = Field(..., min_length=1, max_length=100)
    currency: str = Field(..., min_length=3, max_length=3)
    event_reference: str = Field(..., min_length=1, max_length=50)
    description: Optional[str] = None
    budget_ceiling: Optional[Decimal] = Field(None, gt=Decimal("0"))
    bidding_opens_at: Optional[datetime] = None
    bidding_closes_at: Optional[datetime] = None

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, v: str) -> str:
        return v.upper()

    @model_validator(mode="after")
    def validate_bidding_window(self) -> "CreateEventRequest":
        if self.bidding_opens_at and self.bidding_closes_at:
            if self.bidding_closes_at <= self.bidding_opens_at:
                raise ValueError("bidding_closes_at must be after bidding_opens_at")
        return self


class UpdateEventRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    category_code: Optional[str] = Field(None, min_length=1, max_length=100)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    budget_ceiling: Optional[Decimal] = Field(None, gt=Decimal("0"))
    bidding_opens_at: Optional[datetime] = None
    bidding_closes_at: Optional[datetime] = None

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, v: Optional[str]) -> Optional[str]:
        return v.upper() if v else v


class EventListParams(BaseModel):
    status: Optional[EventStatus] = None
    category_code: Optional[str] = None
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class EventResponse(BaseModel):
    event_id: UUID
    event_reference: str
    title: str
    description: Optional[str]
    event_type: str
    category_code: str
    status: str
    bidding_opens_at: Optional[datetime]
    bidding_closes_at: Optional[datetime]
    currency: str
    budget_ceiling: Optional[Decimal]
    created_by: str
    awarded_to_supplier_id: Optional[UUID]
    awarded_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    @field_validator("currency", mode="before")
    @classmethod
    def strip_currency(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v

    model_config = ConfigDict(from_attributes=True)
