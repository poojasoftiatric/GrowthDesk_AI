import logging
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.core.config import Settings
from app.core.logging import SecretRedactionFilter, StructuredJsonFormatter, sanitize_log_text
from app.schemas.campaign import CampaignCreate
from app.schemas.creator import CreatorCreate


def test_log_sanitization_redacts_jwt_and_secrets() -> None:
    cfg = Settings(GROQ_API_KEY="gsk_secret_demo_key_123456")
    raw = "Auth header Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signature_abc with gsk_secret_demo_key_123456"
    sanitized = sanitize_log_text(raw, cfg)
    assert "eyJhbGciOiJIUzI1NiJ9" not in sanitized
    assert "gsk_secret_demo_key_123456" not in sanitized
    assert "***REDACTED_TOKEN***" in sanitized
    assert "***REDACTED***" in sanitized


def test_structured_formatter_drops_sensitive_extra_keys() -> None:
    formatter = StructuredJsonFormatter()
    filt = SecretRedactionFilter()
    record = logging.LogRecord(
        name="growthdesk.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="login_attempt",
        args=(),
        exc_info=None,
    )
    record.authorization = "Bearer should-not-appear"
    record.password = "SecretPassword!123"
    record.request_id = "req-123"
    filt.filter(record)
    rendered = formatter.format(record)
    assert "should-not-appear" not in rendered
    assert "SecretPassword!123" not in rendered
    assert "req-123" in rendered


def test_campaign_create_schema_validates_dates_and_budget() -> None:
    with pytest.raises(PydanticValidationError):
        CampaignCreate(
            name="Invalid Date Campaign",
            objective="lead_gen",
            channel="linkedin",
            budget=Decimal("1000.00"),
            target_audience="B2B SaaS CMOs",
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 10),
        )

    with pytest.raises(PydanticValidationError):
        CampaignCreate(
            name="Completed Start Campaign",
            objective="lead_gen",
            status="completed",
            channel="linkedin",
            budget=Decimal("1000.00"),
            target_audience="B2B SaaS CMOs",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 30),
        )


def test_creator_create_normalizes_handle_and_validates_engagement() -> None:
    creator = CreatorCreate(
        name="Maya Lin",
        handle="Maya.Growth",
        platform="tiktok",
        niche="SaaS Productivity",
        followers_count=45000,
        engagement_rate=Decimal("4.85"),
        avg_cpm=Decimal("18.50"),
        contact_email="maya@example.com",
    )
    assert creator.handle == "@maya.growth"

    with pytest.raises(PydanticValidationError):
        CreatorCreate(
            name="Bad Engagement",
            handle="@bad",
            platform="instagram",
            niche="Tech",
            followers_count=1000,
            engagement_rate=Decimal("120.00"),
            avg_cpm=Decimal("10.00"),
            contact_email="bad@example.com",
        )
