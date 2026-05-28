"""Initial schema — sourcing_events, event_invitations, bids, event_audit_log

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-05-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # sourcing_events
    # ------------------------------------------------------------------
    op.create_table(
        "sourcing_events",
        sa.Column(
            "event_id",
            mssql.UNIQUEIDENTIFIER(),
            server_default=sa.text("NEWID()"),
            nullable=False,
        ),
        sa.Column("event_reference", mssql.NVARCHAR(length=50), nullable=False),
        sa.Column("title", mssql.NVARCHAR(length=255), nullable=False),
        sa.Column("description", mssql.NVARCHAR(None), nullable=True),
        sa.Column("event_type", mssql.NVARCHAR(length=50), nullable=False),
        sa.Column("category_code", mssql.NVARCHAR(length=100), nullable=False),
        sa.Column(
            "status",
            mssql.NVARCHAR(length=50),
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("bidding_opens_at", mssql.DATETIME2(), nullable=True),
        sa.Column("bidding_closes_at", mssql.DATETIME2(), nullable=True),
        sa.Column("currency", mssql.NCHAR(length=3), nullable=False),
        sa.Column("budget_ceiling", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("created_by", mssql.NVARCHAR(length=255), nullable=False),
        sa.Column("awarded_to_supplier_id", mssql.UNIQUEIDENTIFIER(), nullable=True),
        sa.Column("awarded_at", mssql.DATETIME2(), nullable=True),
        sa.Column(
            "created_at",
            mssql.DATETIME2(),
            nullable=False,
            server_default=sa.text("GETUTCDATE()"),
        ),
        sa.Column(
            "updated_at",
            mssql.DATETIME2(),
            nullable=False,
            server_default=sa.text("GETUTCDATE()"),
        ),
        sa.PrimaryKeyConstraint("event_id", name="pk_sourcing_events"),
        sa.UniqueConstraint("event_reference", name="uq_sourcing_events_reference"),
        sa.CheckConstraint(
            "event_type IN ('RFQ', 'RFP', 'REVERSE_AUCTION')",
            name="ck_sourcing_events_event_type",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT','PUBLISHED','BIDDING_OPEN','BIDDING_CLOSED','AWARDED','CANCELLED')",
            name="ck_sourcing_events_status",
        ),
    )
    op.create_index(
        "ix_sourcing_events_status_category",
        "sourcing_events",
        ["status", "category_code"],
    )
    op.create_index("ix_sourcing_events_created_by", "sourcing_events", ["created_by"])
    # Filtered index — SQL Server syntax; not expressible via op.create_index
    op.execute(
        "CREATE INDEX ix_sourcing_events_bidding_closes_at "
        "ON sourcing_events (bidding_closes_at) "
        "WHERE status = 'BIDDING_OPEN'"
    )

    # ------------------------------------------------------------------
    # event_invitations
    # ------------------------------------------------------------------
    op.create_table(
        "event_invitations",
        sa.Column(
            "invitation_id",
            mssql.UNIQUEIDENTIFIER(),
            server_default=sa.text("NEWID()"),
            nullable=False,
        ),
        sa.Column("event_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("supplier_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("eligibility_snapshot", mssql.NVARCHAR(None), nullable=False),
        sa.Column(
            "invitation_status",
            mssql.NVARCHAR(length=50),
            nullable=False,
            server_default="SENT",
        ),
        sa.Column(
            "invited_at",
            mssql.DATETIME2(),
            nullable=False,
            server_default=sa.text("GETUTCDATE()"),
        ),
        sa.Column("responded_at", mssql.DATETIME2(), nullable=True),
        sa.Column("invited_by", mssql.NVARCHAR(length=255), nullable=False),
        sa.PrimaryKeyConstraint("invitation_id", name="pk_event_invitations"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["sourcing_events.event_id"],
            name="fk_invitations_event",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "event_id", "supplier_id", name="uq_invitation_event_supplier"
        ),
        sa.CheckConstraint(
            "invitation_status IN ('SENT','ACCEPTED','DECLINED','WITHDRAWN')",
            name="ck_invitation_status",
        ),
    )
    op.create_index(
        "ix_event_invitations_supplier_status",
        "event_invitations",
        ["supplier_id", "invitation_status"],
    )

    # ------------------------------------------------------------------
    # bids
    # ------------------------------------------------------------------
    op.create_table(
        "bids",
        sa.Column(
            "bid_id",
            mssql.UNIQUEIDENTIFIER(),
            server_default=sa.text("NEWID()"),
            nullable=False,
        ),
        sa.Column("event_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("supplier_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("invitation_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("bid_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", mssql.NCHAR(length=3), nullable=False),
        sa.Column("technical_proposal_url", mssql.NVARCHAR(length=1000), nullable=True),
        sa.Column("notes", mssql.NVARCHAR(None), nullable=True),
        sa.Column(
            "is_withdrawn",
            sa.Boolean(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("eligibility_snapshot", mssql.NVARCHAR(None), nullable=False),
        sa.Column(
            "submitted_at",
            mssql.DATETIME2(),
            nullable=False,
            server_default=sa.text("GETUTCDATE()"),
        ),
        sa.Column(
            "updated_at",
            mssql.DATETIME2(),
            nullable=False,
            server_default=sa.text("GETUTCDATE()"),
        ),
        sa.PrimaryKeyConstraint("bid_id", name="pk_bids"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["sourcing_events.event_id"],
            name="fk_bids_event",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invitation_id"],
            ["event_invitations.invitation_id"],
            name="fk_bids_invitation",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("bid_amount > 0", name="ck_bids_amount_positive"),
    )
    # Filtered indexes and one-active-bid-per-supplier-per-event unique constraint
    op.execute(
        "CREATE INDEX ix_bids_event_id_active "
        "ON bids (event_id) WHERE is_withdrawn = 0"
    )
    op.execute(
        "CREATE INDEX ix_bids_supplier_id_active "
        "ON bids (supplier_id) WHERE is_withdrawn = 0"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_bids_supplier_event_active "
        "ON bids (event_id, supplier_id) WHERE is_withdrawn = 0"
    )

    # ------------------------------------------------------------------
    # event_audit_log
    # ------------------------------------------------------------------
    op.create_table(
        "event_audit_log",
        sa.Column(
            "log_id",
            mssql.UNIQUEIDENTIFIER(),
            server_default=sa.text("NEWID()"),
            nullable=False,
        ),
        sa.Column("event_id", mssql.UNIQUEIDENTIFIER(), nullable=False),
        sa.Column("action", mssql.NVARCHAR(length=100), nullable=False),
        sa.Column("actor_id", mssql.NVARCHAR(length=255), nullable=False),
        sa.Column("actor_role", mssql.NVARCHAR(length=50), nullable=False),
        sa.Column("payload", mssql.NVARCHAR(None), nullable=True),
        sa.Column(
            "performed_at",
            mssql.DATETIME2(),
            nullable=False,
            server_default=sa.text("GETUTCDATE()"),
        ),
        sa.Column("correlation_id", mssql.NVARCHAR(length=100), nullable=True),
        sa.PrimaryKeyConstraint("log_id", name="pk_event_audit_log"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["sourcing_events.event_id"],
            name="fk_audit_log_event",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "action IN ("
            "'EVENT_CREATED','EVENT_PUBLISHED','BIDDING_OPENED','BIDDING_CLOSED',"
            "'SUPPLIER_INVITED','INVITATION_ACCEPTED','INVITATION_DECLINED','INVITATION_WITHDRAWN',"
            "'BID_SUBMITTED','BID_UPDATED','BID_WITHDRAWN','EVENT_AWARDED','EVENT_CANCELLED'"
            ")",
            name="ck_audit_log_action",
        ),
    )
    op.create_index(
        "ix_event_audit_log_event_performed",
        "event_audit_log",
        ["event_id", "performed_at"],
    )
    op.create_index(
        "ix_event_audit_log_correlation_id",
        "event_audit_log",
        ["correlation_id"],
    )


def downgrade() -> None:
    op.drop_table("event_audit_log")
    op.drop_table("bids")
    op.drop_table("event_invitations")
    op.drop_table("sourcing_events")
