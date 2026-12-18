import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import (
    CampaignObjective,
    CampaignStatus,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    DeliverableStatus,
    MarketingChannel,
)


def _enum_col(enum_cls: type[Enum]) -> SAEnum:
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=50,
        values_callable=lambda items: [item.value for item in items],
    )


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[CampaignObjective] = mapped_column(_enum_col(CampaignObjective), nullable=False)
    status: Mapped[CampaignStatus] = mapped_column(
        _enum_col(CampaignStatus), nullable=False, default=CampaignStatus.DRAFT
    )
    channel: Mapped[MarketingChannel] = mapped_column(_enum_col(MarketingChannel), nullable=False)
    budget: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    spent: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    target_audience: Mapped[str] = mapped_column(Text, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    kpi_target: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    data_origin: Mapped[DataOrigin] = mapped_column(
        _enum_col(DataOrigin), nullable=False, default=DataOrigin.USER_CREATED
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    creator_assignments: Mapped[list["CampaignCreator"]] = relationship(
        back_populates="campaign", passive_deletes=True
    )
    metrics: Mapped[list["CampaignMetric"]] = relationship(back_populates="campaign", passive_deletes=True)


class Creator(Base):
    __tablename__ = "creators"
    __table_args__ = (
        Index(
            "uq_creator_workspace_handle_active",
            "workspace_id",
            "handle",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    handle: Mapped[str] = mapped_column(String(120), nullable=False)
    platform: Mapped[CreatorPlatform] = mapped_column(_enum_col(CreatorPlatform), nullable=False)
    niche: Mapped[str] = mapped_column(String(120), nullable=False)
    followers_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    engagement_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    avg_cpm: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[CreatorStatus] = mapped_column(
        _enum_col(CreatorStatus), nullable=False, default=CreatorStatus.PROSPECT
    )
    contact_email: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_origin: Mapped[DataOrigin] = mapped_column(
        _enum_col(DataOrigin), nullable=False, default=DataOrigin.USER_CREATED
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    assignments: Mapped[list["CampaignCreator"]] = relationship(
        back_populates="creator", passive_deletes=True
    )


class CampaignCreator(Base):
    __tablename__ = "campaign_creators"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("campaigns.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("creators.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    deliverable_type: Mapped[str] = mapped_column(String(200), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[DeliverableStatus] = mapped_column(
        _enum_col(DeliverableStatus), nullable=False, default=DeliverableStatus.ASSIGNED
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    campaign: Mapped["Campaign"] = relationship(back_populates="creator_assignments")
    creator: Mapped["Creator"] = relationship(back_populates="assignments")


class CampaignMetric(Base):
    __tablename__ = "campaign_metrics"
    __table_args__ = (UniqueConstraint("campaign_id", "metric_date", name="uq_campaign_metric_date"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("campaigns.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    metric_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    impressions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clicks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conversions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    spend: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    data_origin: Mapped[DataOrigin] = mapped_column(
        _enum_col(DataOrigin), nullable=False, default=DataOrigin.USER_CREATED
    )

    campaign: Mapped["Campaign"] = relationship(back_populates="metrics")
