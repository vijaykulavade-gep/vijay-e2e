import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, ForeignKey, Numeric
from sqlalchemy.dialects.mssql import DATETIME2, NCHAR, NVARCHAR, UNIQUEIDENTIFIER

from app.database import Base


class Bid(Base):
    __tablename__ = "bids"

    bid_id = Column(UNIQUEIDENTIFIER, primary_key=True, default=uuid.uuid4)
    event_id = Column(
        UNIQUEIDENTIFIER,
        ForeignKey("sourcing_events.event_id", ondelete="CASCADE"),
        nullable=False,
    )
    supplier_id = Column(UNIQUEIDENTIFIER, nullable=False)
    invitation_id = Column(
        UNIQUEIDENTIFIER,
        ForeignKey("event_invitations.invitation_id", ondelete="CASCADE"),
        nullable=False,
    )
    bid_amount = Column(Numeric(18, 2), nullable=False)
    currency = Column(NCHAR(3), nullable=False)
    technical_proposal_url = Column(NVARCHAR(1000), nullable=True)
    notes = Column(NVARCHAR(None), nullable=True)
    is_withdrawn = Column(Boolean, nullable=False, default=False)
    eligibility_snapshot = Column(NVARCHAR(None), nullable=False)
    submitted_at = Column(DATETIME2, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DATETIME2,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
