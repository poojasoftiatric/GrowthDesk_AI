import re
import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import (
    CampaignStatus,
    CreatorPlatform,
    CreatorStatus,
    DataOrigin,
    DeliverableStatus,
    MarketingChannel,
)

HANDLE_RE = re.compile(r"^@[a-z0-9._-]{2,118}$")


def normalize_creator_handle(raw_handle: str) -> str:
    cleaned = raw_handle.strip().lower()
    if not cleaned.startswith("@"):
        cleaned = f"@{cleaned}"
    if not HANDLE_RE.match(cleaned):
        raise ValueError("Creator handle must contain 2-118 lowercase letters, numbers, '.', '_', or '-'.")
    return cleaned


class CreatorCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    handle: str = Field(min_length=2, max_length=120)
    platform: CreatorPlatform
    niche: str = Field(min_length=2, max_length=120)
    followers_count: int = Field(ge=0, le=1_000_000_000)
    engagement_rate: Decimal = Field(ge=Decimal("0.00"), le=Decimal("100.00"), max_digits=5, decimal_places=2)
    avg_cpm: Decimal = Field(ge=Decimal("0.00"), max_digits=10, decimal_places=2)
    status: CreatorStatus = CreatorStatus.PROSPECT
    contact_email: EmailStr
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("name", "niche")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("handle")
    @classmethod
    def validate_handle(cls, value: str) -> str:
        return normalize_creator_handle(value)


class CreatorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    handle: str | None = Field(default=None, min_length=2, max_length=120)
    platform: CreatorPlatform | None = None
    niche: str | None = Field(default=None, min_length=2, max_length=120)
    followers_count: int | None = Field(default=None, ge=0, le=1_000_000_000)
    engagement_rate: Decimal | None = Field(
        default=None, ge=Decimal("0.00"), le=Decimal("100.00"), max_digits=5, decimal_places=2
    )
    avg_cpm: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=10, decimal_places=2)
    status: CreatorStatus | None = None
    contact_email: EmailStr | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("name", "niche")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("handle")
    @classmethod
    def validate_optional_handle(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_creator_handle(value)


class CreatorRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    handle: str
    platform: CreatorPlatform
    niche: str
    followers_count: int
    engagement_rate: Decimal
    avg_cpm: Decimal
    status: CreatorStatus
    contact_email: EmailStr
    notes: str | None = None
    data_origin: DataOrigin
    active_assignments_count: int = 0
    created_at: datetime
    updated_at: datetime


class CreatorAssignmentRead(BaseModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    campaign_name: str
    campaign_status: CampaignStatus
    campaign_channel: MarketingChannel
    deliverable_type: str
    fee: Decimal
    status: DeliverableStatus
    due_date: date
    asset_id: uuid.UUID | None = None
    created_at: datetime


class CreatorDetailRead(CreatorRead):
    assignments: list[CreatorAssignmentRead] = Field(default_factory=list)
