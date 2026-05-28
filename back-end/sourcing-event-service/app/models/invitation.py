import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, ForeignKey
from sqlalchemy.dialects.mssql import DATETIME2, NVARCHAR, UNIQUEIDENTIFIER

from app.database import Base


class InvitationStatus(str, enum.Enum):
    SENT = "SENT"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"
    WITHDRAWN = "WITHDRAWN"


class EventInvitation(Base):
    __tablename__ = "event_invitations"

    invitation_id = Column(UNIQUEIDENTIFIER, primary_key=True, default=uuid.uuid4)
    event_id = Column(
        UNIQUEIDENTIFIER,
        ForeignKey("sourcing_events.event_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    supplier_id = Column(UNIQUEIDENTIFIER, nullable=False)
    eligibility_snapshot = Column(NVARCHAR(None), nullable=False)
    invitation_status = Column(NVARCHAR(50), nullable=False, default=InvitationStatus.SENT.value)
    invited_at = Column(DATETIME2, nullable=False, default=lambda: datetime.now(timezone.utc))
    responded_at = Column(DATETIME2, nullable=True)
    invited_by = Column(NVARCHAR(255), nullable=False)
