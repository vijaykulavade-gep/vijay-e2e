import json
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class AuditLogEntryResponse(BaseModel):
    log_id: UUID
    event_id: UUID
    action: str
    actor_id: str
    actor_role: str
    payload: Optional[dict[str, Any]] = None
    performed_at: datetime
    correlation_id: Optional[str] = None

    @field_validator("payload", mode="before")
    @classmethod
    def parse_payload(cls, v) -> Optional[dict[str, Any]]:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except (json.JSONDecodeError, ValueError):
                return None
        return v

    model_config = ConfigDict(from_attributes=True)
