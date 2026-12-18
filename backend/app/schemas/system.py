from typing import Literal

from pydantic import BaseModel

IntegrationState = Literal["connected", "configured", "not_configured", "unavailable"]


class IntegrationStatus(BaseModel):
    name: str
    configured: bool
    status: IntegrationState
    message: str
    setup_hint: str | None = None
    latency_ms: float | None = None
    details: dict[str, str | int | bool | None] = {}


class HealthResponse(BaseModel):
    app_name: str
    environment: str
    overall_status: Literal["healthy", "degraded"]
    integrations: dict[str, IntegrationStatus]


class ExternalPublishingCapability(BaseModel):
    connected: bool
    message: str


class CapabilitiesResponse(BaseModel):
    app_name: str
    environment: str
    demo_mode_active: bool
    integrations: dict[str, IntegrationStatus]
    external_publishing: dict[str, ExternalPublishingCapability]
    features: dict[str, bool]
