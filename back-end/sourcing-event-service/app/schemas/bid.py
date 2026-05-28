import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SubmitBidRequest(BaseModel):
    bid_amount: Decimal = Field(..., gt=Decimal("0"))
    currency: str = Field(..., min_length=3, max_length=3)
    technical_proposal_url: Optional[str] = Field(None, max_length=1000)
    notes: Optional[str] = None

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, v: str) -> str:
        return v.upper()


class UpdateBidRequest(BaseModel):
    bid_amount: Optional[Decimal] = Field(None, gt=Decimal("0"))
    technical_proposal_url: Optional[str] = Field(None, max_length=1000)
    notes: Optional[str] = None


class BidResponse(BaseModel):
    bid_id: UUID
    event_id: UUID
    supplier_id: UUID
    invitation_id: UUID
    bid_amount: Decimal
    currency: str
    technical_proposal_url: Optional[str]
    notes: Optional[str]
    is_withdrawn: bool
    submitted_at: datetime
    updated_at: datetime
    eligibility_snapshot: Optional[dict[str, Any]] = None

    @field_validator("currency", mode="before")
    @classmethod
    def strip_currency(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v

    @field_validator("eligibility_snapshot", mode="before")
    @classmethod
    def parse_snapshot(cls, v) -> Optional[dict[str, Any]]:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except (json.JSONDecodeError, ValueError):
                return None
        return v

    model_config = ConfigDict(from_attributes=True)
