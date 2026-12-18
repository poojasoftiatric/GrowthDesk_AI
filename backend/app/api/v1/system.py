from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.schemas.system import CapabilitiesResponse, HealthResponse
from app.services.system_service import build_capabilities_report, build_health_report

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/health", response_model=HealthResponse)
async def get_system_health(
    probe_external: bool = Query(
        default=True,
        description="Probe configured external services (Groq, Pinecone, AWS S3) in addition to PostgreSQL.",
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Check connectivity and readiness for PostgreSQL, Groq, Pinecone, and AWS S3."""
    return await build_health_report(db=db, settings=settings, probe_external=probe_external)


@router.get("/capabilities", response_model=CapabilitiesResponse)
async def get_system_capabilities(
    probe_external: bool = Query(
        default=False,
        description="Run live probes on configured external services.",
    ),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CapabilitiesResponse:
    """Return integration status indicators, demo mode status, and supported capabilities."""
    return await build_capabilities_report(db=db, settings=settings, probe_external=probe_external)
