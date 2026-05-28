from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AwardEventRequest(BaseModel):
    supplier_id: UUID


class AwardResponse(BaseModel):
    event_id: UUID
    event_reference: str
    title: str
    status: str
    awarded_to_supplier_id: UUID
    awarded_at: datetime

    model_config = ConfigDict(from_attributes=True)
