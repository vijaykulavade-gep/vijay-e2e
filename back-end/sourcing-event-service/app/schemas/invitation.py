import json
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class InviteSupplierRequest(BaseModel):
    supplier_id: UUID


class InvitationResponse(BaseModel):
    invitation_id: UUID
    event_id: UUID
    supplier_id: UUID
    invitation_status: str
    invited_at: datetime
    responded_at: Optional[datetime]
    invited_by: str
    eligibility_snapshot: Optional[dict[str, Any]] = None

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
