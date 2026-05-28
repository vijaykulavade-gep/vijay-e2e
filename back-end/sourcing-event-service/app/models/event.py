import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, Numeric
from sqlalchemy.dialects.mssql import DATETIME2, NCHAR, NVARCHAR, UNIQUEIDENTIFIER

from app.database import Base


class EventStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    BIDDING_OPEN = "BIDDING_OPEN"
    BIDDING_CLOSED = "BIDDING_CLOSED"
    AWARDED = "AWARDED"
    CANCELLED = "CANCELLED"


class EventType(str, enum.Enum):
    RFQ = "RFQ"
    RFP = "RFP"
    REVERSE_AUCTION = "REVERSE_AUCTION"


VALID_TRANSITIONS: dict[EventStatus, set[EventStatus]] = {
    EventStatus.DRAFT: {EventStatus.PUBLISHED, EventStatus.CANCELLED},
    EventStatus.PUBLISHED: {EventStatus.BIDDING_OPEN, EventStatus.CANCELLED},
    EventStatus.BIDDING_OPEN: {EventStatus.BIDDING_CLOSED},
    EventStatus.BIDDING_CLOSED: {EventStatus.AWARDED, EventStatus.CANCELLED},
    EventStatus.AWARDED: set(),
    EventStatus.CANCELLED: set(),
}


class SourcingEvent(Base):
    __tablename__ = "sourcing_events"

    event_id = Column(UNIQUEIDENTIFIER, primary_key=True, default=uuid.uuid4)
    event_reference = Column(NVARCHAR(50), unique=True, nullable=False)
    title = Column(NVARCHAR(255), nullable=False)
    description = Column(NVARCHAR(None), nullable=True)
    event_type = Column(NVARCHAR(50), nullable=False)
    category_code = Column(NVARCHAR(100), nullable=False)
    status = Column(NVARCHAR(50), nullable=False, default=EventStatus.DRAFT.value)
    bidding_opens_at = Column(DATETIME2, nullable=True)
    bidding_closes_at = Column(DATETIME2, nullable=True)
    currency = Column(NCHAR(3), nullable=False)
    budget_ceiling = Column(Numeric(18, 2), nullable=True)
    created_by = Column(NVARCHAR(255), nullable=False)
    awarded_to_supplier_id = Column(UNIQUEIDENTIFIER, nullable=True)
    awarded_at = Column(DATETIME2, nullable=True)
    created_at = Column(DATETIME2, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DATETIME2,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
