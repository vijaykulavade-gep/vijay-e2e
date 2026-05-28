import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, ForeignKey
from sqlalchemy.dialects.mssql import DATETIME2, NVARCHAR, UNIQUEIDENTIFIER

from app.database import Base


class AuditAction(str, enum.Enum):
    EVENT_CREATED = "EVENT_CREATED"
    EVENT_PUBLISHED = "EVENT_PUBLISHED"
    BIDDING_OPENED = "BIDDING_OPENED"
    BIDDING_CLOSED = "BIDDING_CLOSED"
    SUPPLIER_INVITED = "SUPPLIER_INVITED"
    INVITATION_ACCEPTED = "INVITATION_ACCEPTED"
    INVITATION_DECLINED = "INVITATION_DECLINED"
    INVITATION_WITHDRAWN = "INVITATION_WITHDRAWN"
    BID_SUBMITTED = "BID_SUBMITTED"
    BID_UPDATED = "BID_UPDATED"
    BID_WITHDRAWN = "BID_WITHDRAWN"
    EVENT_AWARDED = "EVENT_AWARDED"
    EVENT_CANCELLED = "EVENT_CANCELLED"


class EventAuditLog(Base):
    __tablename__ = "event_audit_log"

    log_id = Column(UNIQUEIDENTIFIER, primary_key=True, default=uuid.uuid4)
    event_id = Column(
        UNIQUEIDENTIFIER,
        ForeignKey("sourcing_events.event_id", ondelete="CASCADE"),
        nullable=False,
    )
    action = Column(NVARCHAR(100), nullable=False)
    actor_id = Column(NVARCHAR(255), nullable=False)
    actor_role = Column(NVARCHAR(50), nullable=False)
    payload = Column(NVARCHAR(None), nullable=True)
    performed_at = Column(DATETIME2, nullable=False, default=lambda: datetime.now(timezone.utc))
    correlation_id = Column(NVARCHAR(100), nullable=True)
