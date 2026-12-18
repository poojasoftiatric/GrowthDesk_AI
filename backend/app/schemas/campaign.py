import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import (
    CampaignObjective,
    CampaignStatus,
    DataOrigin,
    DeliverableStatus,
    MarketingChannel,
)


class CampaignCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    objective: CampaignObjective
    status: CampaignStatus = CampaignStatus.DRAFT
    channel: MarketingChannel
    budget: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    spent: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    target_audience: str = Field(min_length=3, max_length=2000)
    start_date: date
    end_date: date
    kpi_target: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", "target_audience")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @model_validator(mode="after")
    def validate_dates_and_initial_status(self) -> "CampaignCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        if self.status == CampaignStatus.COMPLETED:
            raise ValueError("A newly created campaign cannot start in 'completed' status.")
        return self


class CampaignUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    objective: CampaignObjective | None = None
    status: CampaignStatus | None = None
    channel: MarketingChannel | None = None
    budget: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    spent: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    target_audience: str | None = Field(default=None, min_length=3, max_length=2000)
    start_date: date | None = None
    end_date: date | None = None
    kpi_target: dict[str, Any] | None = None

    @field_validator("name", "target_audience")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @model_validator(mode="after")
    def validate_optional_date_pair(self) -> "CampaignUpdate":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        return self


class CampaignCreatorCreate(BaseModel):
    creator_id: uuid.UUID
    deliverable_type: str = Field(min_length=2, max_length=200)
    fee: Decimal = Field(ge=Decimal("0.00"), max_digits=10, decimal_places=2)
    due_date: date
    asset_id: uuid.UUID | None = None

    @field_validator("deliverable_type")
    @classmethod
    def strip_deliverable(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("deliverable_type cannot be blank.")
        return cleaned


class CampaignCreatorUpdate(BaseModel):
    deliverable_type: str | None = Field(default=None, min_length=2, max_length=200)
    fee: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=10, decimal_places=2)
    status: DeliverableStatus | None = None
    due_date: date | None = None
    asset_id: uuid.UUID | None = None

    @field_validator("deliverable_type")
    @classmethod
    def strip_optional_deliverable(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("deliverable_type cannot be blank.")
        return cleaned


class CampaignCreatorRead(BaseModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    creator_id: uuid.UUID
    creator_name: str
    creator_handle: str
    creator_platform: str
    deliverable_type: str
    fee: Decimal
    status: DeliverableStatus
    due_date: date
    asset_id: uuid.UUID | None = None
    created_at: datetime


class CampaignMetricsSummary(BaseModel):
    impressions: int = 0
    clicks: int = 0
    conversions: int = 0
    tracked_spend: Decimal = Decimal("0.00")
    revenue: Decimal = Decimal("0.00")
    roas: float = 0.0
    ctr_percent: float = 0.0


class CampaignRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    objective: CampaignObjective
    status: CampaignStatus
    channel: MarketingChannel
    budget: Decimal
    spent: Decimal
    target_audience: str
    start_date: date
    end_date: date
    kpi_target: dict[str, Any]
    data_origin: DataOrigin
    assigned_creators_count: int = 0
    metrics_summary: CampaignMetricsSummary = Field(default_factory=CampaignMetricsSummary)
    created_at: datetime
    updated_at: datetime


class CampaignDetailRead(CampaignRead):
    creator_assignments: list[CampaignCreatorRead] = Field(default_factory=list)
