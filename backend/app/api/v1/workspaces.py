from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WorkspaceContext, get_current_user, require_roles, require_workspace_access
from app.core.database import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.auth import WorkspaceCreate, WorkspaceMemberRead, WorkspaceRead
from app.services.auth_service import (
    create_workspace_for_user,
    list_user_workspaces,
    list_workspace_members,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@router.get("", response_model=list[WorkspaceRead])
async def get_accessible_workspaces(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceRead]:
    """List workspaces the authenticated user is authorized to access."""
    return await list_user_workspaces(db, current_user.id)


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreate,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceRead:
    """Create a new isolated workspace with a dedicated Pinecone namespace (Admin only)."""
    return await create_workspace_for_user(db, creator=admin_user, payload=payload)


@router.get("/current")
async def get_current_workspace_context(
    ctx: WorkspaceContext = Depends(require_workspace_access),
) -> dict[str, str]:
    """Verify workspace-level isolation and return active workspace metadata."""
    return {
        "workspace_id": str(ctx.workspace.id),
        "workspace_name": ctx.workspace.name,
        "pinecone_namespace": ctx.workspace.pinecone_namespace,
        "member_role": ctx.member_role.value,
        "user_email": ctx.user.email,
    }


@router.get("/current/members", response_model=list[WorkspaceMemberRead])
async def get_current_workspace_members(
    ctx: WorkspaceContext = Depends(require_workspace_access),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceMemberRead]:
    """List team members belonging to the authenticated workspace for attribution and task assignment."""
    return await list_workspace_members(db, ctx.workspace.id)
