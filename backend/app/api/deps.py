import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import AuthenticationError, AuthorizationError, NotFoundError
from app.core.security import decode_access_token
from app.models.enums import UserRole
from app.models.user import User, Workspace, WorkspaceMember
from app.services.auth_service import get_user_by_id

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(slots=True)
class WorkspaceContext:
    user: User
    workspace: Workspace
    member_role: UserRole


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Resolve and validate the authenticated user from a Bearer JWT."""
    if not credentials or not credentials.credentials:
        raise AuthenticationError("Missing Bearer authentication token.")

    payload = decode_access_token(credentials.credentials, settings=settings)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AuthenticationError("Invalid user identifier in token.") from exc

    user = await get_user_by_id(db, user_id)
    if not user or not user.is_active:
        raise AuthenticationError("Authenticated user is inactive or does not exist.")
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[..., User]:
    """Dependency factory enforcing platform-level user roles."""

    async def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            allowed_display = ", ".join(role.value for role in allowed_roles)
            raise AuthorizationError(
                f"Role '{current_user.role.value}' is not authorized. Required: {allowed_display}."
            )
        return current_user

    return _role_guard


async def require_workspace_access(
    x_workspace_id: uuid.UUID = Header(..., alias="X-Workspace-Id"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceContext:
    """Enforce workspace-level isolation and membership checks for scoped resources."""
    workspace = (
        await db.execute(select(Workspace).where(Workspace.id == x_workspace_id))
    ).scalar_one_or_none()
    if not workspace:
        raise NotFoundError(f"Workspace '{x_workspace_id}' does not exist.")

    membership = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()

    if not membership:
        raise AuthorizationError("Workspace access denied: your account is not a member of this workspace.")

    return WorkspaceContext(user=current_user, workspace=workspace, member_role=membership.role)


async def require_workspace_admin(
    ctx: WorkspaceContext = Depends(require_workspace_access),
) -> WorkspaceContext:
    """Enforce Admin role within the authenticated workspace."""
    if ctx.member_role != UserRole.ADMIN:
        raise AuthorizationError("Workspace Admin role is required for this operation.")
    return ctx
