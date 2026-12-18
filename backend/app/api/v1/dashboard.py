from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, require_workspace_access
from app.core.database import get_db
from app.models.enums import DataOrigin
from app.schemas.analytics import DashboardSummaryResponse
from app.services import analytics_service

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    data_origin: DataOrigin | None = Query(default=None),
    days: int = Query(default=30, ge=1, le=365),
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return read-only workspace KPIs and time-series metrics for the Overview Dashboard."""
    return await analytics_service.get_dashboard_summary_service(
        db,
        ctx.workspace.id,
        ctx.user.id,
        data_origin=data_origin,
        days=days,
    )
