import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    GrowthDeskError,
)
from app.core.logging import get_logger
from app.core.security import hash_password, verify_password
from app.models.enums import UserRole
from app.models.user import User, Workspace, WorkspaceMember
from app.schemas.auth import (
    RegisterRequest,
    WorkspaceCreate,
    WorkspaceMemberRead,
    WorkspaceRead,
)

logger = get_logger("auth")
SLUG_SAFE_RE = re.compile(r"[^a-z0-9]+")


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    normalized = email.lower().strip()
    result = await db.execute(select(User).where(func.lower(User.email) == normalized))
    return result.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def list_user_workspaces(db: AsyncSession, user_id: uuid.UUID) -> list[WorkspaceRead]:
    stmt = (
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user_id)
        .order_by(Workspace.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        WorkspaceRead(
            id=ws.id,
            name=ws.name,
            slug=ws.slug,
            description=ws.description,
            pinecone_namespace=ws.pinecone_namespace,
            is_demo=ws.is_demo,
            member_role=member_role,
        )
        for ws, member_role in rows
    ]


async def list_workspace_members(db: AsyncSession, workspace_id: uuid.UUID) -> list[WorkspaceMemberRead]:
    """List workspace members for accurate team attribution and task assignment."""
    stmt = (
        select(User, WorkspaceMember)
        .join(WorkspaceMember, WorkspaceMember.user_id == User.id)
        .where(WorkspaceMember.workspace_id == workspace_id)
        .order_by(WorkspaceMember.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [
        WorkspaceMemberRead(
            user_id=u.id,
            full_name=u.full_name,
            first_name=u.first_name,
            last_name=u.last_name,
            role=m.role,
            is_active=u.is_active,
            joined_at=m.created_at,
        )
        for u, m in rows
    ]


async def get_workspace_member(
    db: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> WorkspaceMember | None:
    stmt = select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == workspace_id,
        WorkspaceMember.user_id == user_id,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def authenticate_user(db: AsyncSession, email: str, password: str) -> tuple[User, list[WorkspaceRead]]:
    user = await get_user_by_email(db, email)
    if not user or not verify_password(password, user.hashed_password):
        raise AuthenticationError("Invalid email or password.")
    if not user.is_active:
        raise AuthenticationError("User account is disabled.")
    workspaces = await list_user_workspaces(db, user.id)
    return user, workspaces


def _build_personal_workspace_slug(first_name: str, last_name: str, ws_id: uuid.UUID) -> str:
    raw_base = SLUG_SAFE_RE.sub("-", f"{first_name}-{last_name}".lower()).strip("-")
    prefix = (raw_base[:48].strip("-") or "studio")
    return f"{prefix}-{ws_id.hex[:8]}"


async def register_user(db: AsyncSession, payload: RegisterRequest) -> tuple[User, list[WorkspaceRead]]:
    """Register a new user with an isolated workspace and Admin membership inside that workspace."""
    normalized_email = str(payload.email).strip().lower()
    existing = await get_user_by_email(db, normalized_email)
    if existing:
        raise ConflictError("An account with this email address already exists.")

    full_name = f"{payload.first_name} {payload.last_name}".strip()[:160]
    user = User(
        id=uuid.uuid4(),
        email=normalized_email,
        full_name=full_name,
        first_name=payload.first_name,
        last_name=payload.last_name,
        mobile_number=payload.mobile_number,
        hashed_password=hash_password(payload.password),
        role=UserRole.MARKETING_TEAM,
        is_active=True,
    )

    ws_id = uuid.uuid4()
    workspace = Workspace(
        id=ws_id,
        name=f"{full_name}'s Studio"[:160],
        slug=_build_personal_workspace_slug(payload.first_name, payload.last_name, ws_id),
        description="Isolated marketing operations workspace created at account registration.",
        pinecone_namespace=f"ws_{ws_id.hex}",
        is_demo=False,
    )
    membership = WorkspaceMember(
        workspace_id=ws_id,
        user_id=user.id,
        role=UserRole.ADMIN,
    )

    db.add(user)
    db.add(workspace)
    db.add(membership)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("An account with this email address already exists.") from exc

    await db.refresh(user)
    await db.refresh(workspace)

    logger.info(
        "user_registered",
        extra={
            "user_id": str(user.id),
            "workspace_id": str(workspace.id),
        },
    )

    return user, [
        WorkspaceRead(
            id=workspace.id,
            name=workspace.name,
            slug=workspace.slug,
            description=workspace.description,
            pinecone_namespace=workspace.pinecone_namespace,
            is_demo=workspace.is_demo,
            member_role=membership.role,
        )
    ]


async def create_workspace_for_user(
    db: AsyncSession,
    creator: User,
    payload: WorkspaceCreate,
) -> WorkspaceRead:
    existing = await db.execute(select(Workspace).where(Workspace.slug == payload.slug))
    if existing.scalar_one_or_none():
        raise GrowthDeskError(f"Workspace slug '{payload.slug}' already exists.", status_code=409)

    ws_id = uuid.uuid4()
    workspace = Workspace(
        id=ws_id,
        name=payload.name.strip(),
        slug=payload.slug.strip(),
        description=payload.description,
        pinecone_namespace=f"ws_{ws_id.hex}",
        is_demo=False,
    )
    membership = WorkspaceMember(
        workspace_id=ws_id,
        user_id=creator.id,
        role=UserRole.ADMIN,
    )
    db.add(workspace)
    db.add(membership)
    await db.commit()
    await db.refresh(workspace)
    return WorkspaceRead(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        description=workspace.description,
        pinecone_namespace=workspace.pinecone_namespace,
        is_demo=workspace.is_demo,
        member_role=membership.role,
    )


async def bootstrap_demo_auth(db: AsyncSession, settings: Settings) -> dict[str, str]:
    """Idempotently create demo Admin/Marketing Team users and isolated workspaces."""
    demo_ws_slug = "growthdesk-demo"
    ws_result = await db.execute(select(Workspace).where(Workspace.slug == demo_ws_slug))
    demo_ws = ws_result.scalar_one_or_none()
    if not demo_ws:
        demo_ws = Workspace(
            name="GrowthDesk Demo Workspace",
            slug=demo_ws_slug,
            description="Primary workspace for exploring GrowthDesk AI demo campaigns, creators, and RAG.",
            pinecone_namespace="ws_growthdesk_demo",
            is_demo=True,
        )
        db.add(demo_ws)
        await db.flush()

    admin_ws_slug = "executive-sandbox"
    admin_ws_result = await db.execute(select(Workspace).where(Workspace.slug == admin_ws_slug))
    admin_ws = admin_ws_result.scalar_one_or_none()
    if not admin_ws:
        admin_ws = Workspace(
            name="Executive Strategy Workspace",
            slug=admin_ws_slug,
            description="Admin-only isolated workspace to verify workspace-level knowledge isolation.",
            pinecone_namespace="ws_executive_strategy",
            is_demo=True,
        )
        db.add(admin_ws)
        await db.flush()

    admin_user = await get_user_by_email(db, settings.DEMO_ADMIN_EMAIL)
    admin_created = False
    if not admin_user:
        admin_user = User(
            email=settings.DEMO_ADMIN_EMAIL.lower(),
            full_name="Alex Morgan (Admin)",
            hashed_password=hash_password(settings.DEMO_ADMIN_PASSWORD),
            role=UserRole.ADMIN,
            is_active=True,
        )
        db.add(admin_user)
        await db.flush()
        admin_created = True
    else:
        admin_user.role = UserRole.ADMIN
        admin_user.is_active = True

    marketer_user = await get_user_by_email(db, settings.DEMO_MARKETER_EMAIL)
    marketer_created = False
    if not marketer_user:
        marketer_user = User(
            email=settings.DEMO_MARKETER_EMAIL.lower(),
            full_name="Maya Chen (Marketing Team)",
            hashed_password=hash_password(settings.DEMO_MARKETER_PASSWORD),
            role=UserRole.MARKETING_TEAM,
            is_active=True,
        )
        db.add(marketer_user)
        await db.flush()
        marketer_created = True
    else:
        marketer_user.role = UserRole.MARKETING_TEAM
        marketer_user.is_active = True

    desired_memberships = [
        (demo_ws.id, admin_user.id, UserRole.ADMIN),
        (admin_ws.id, admin_user.id, UserRole.ADMIN),
        (demo_ws.id, marketer_user.id, UserRole.MARKETING_TEAM),
    ]
    for workspace_id, user_id, role in desired_memberships:
        existing_member = (
            await db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if not existing_member:
            db.add(WorkspaceMember(workspace_id=workspace_id, user_id=user_id, role=role))
        elif existing_member.role != role:
            existing_member.role = role

    await db.commit()
    return {
        "demo_workspace_id": str(demo_ws.id),
        "admin_workspace_id": str(admin_ws.id),
        "admin_email": admin_user.email,
        "marketer_email": marketer_user.email,
        "admin_created": str(admin_created).lower(),
        "marketer_created": str(marketer_created).lower(),
    }


async def reset_demo_passwords(db: AsyncSession, settings: Settings) -> dict[str, str]:
    """Safely reset demo account passwords to configured .env values in local development only."""
    if settings.APP_ENV != "development" or not settings.DEMO_MODE:
        raise AuthorizationError(
            "Demo password reset is strictly restricted to APP_ENV=development with DEMO_MODE=true."
        )

    await bootstrap_demo_auth(db, settings)

    admin_user = await get_user_by_email(db, settings.DEMO_ADMIN_EMAIL)
    marketer_user = await get_user_by_email(db, settings.DEMO_MARKETER_EMAIL)
    if not admin_user or not marketer_user:
        raise GrowthDeskError("Failed to resolve demo accounts after bootstrap.", status_code=500)

    admin_user.hashed_password = hash_password(settings.DEMO_ADMIN_PASSWORD)
    admin_user.role = UserRole.ADMIN
    admin_user.is_active = True

    marketer_user.hashed_password = hash_password(settings.DEMO_MARKETER_PASSWORD)
    marketer_user.role = UserRole.MARKETING_TEAM
    marketer_user.is_active = True

    await db.commit()
    return {
        "status": "passwords_reset",
        "admin_email": admin_user.email,
        "marketer_email": marketer_user.email,
    }
