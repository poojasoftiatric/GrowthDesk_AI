from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import AuthorizationError
from app.core.rate_limit import enforce_register_rate_limit
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.auth import LoginRequest, MeResponse, RegisterRequest, TokenResponse, UserRead
from app.services.auth_service import (
    authenticate_user,
    bootstrap_demo_auth,
    list_user_workspaces,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _build_token_response(
    user: User,
    workspaces: list,
    settings: Settings,
) -> TokenResponse:
    token = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        email=user.email,
        settings=settings,
    )
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserRead.model_validate(user),
        workspaces=workspaces,
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_register_rate_limit)],
)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Register a new marketing user with an isolated workspace and Admin workspace membership."""
    user, workspaces = await register_user(db, payload)
    return _build_token_response(user=user, workspaces=workspaces, settings=settings)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Authenticate an Admin or Marketing Team user and return a JWT token."""
    user, workspaces = await authenticate_user(db, email=payload.email, password=payload.password)
    return _build_token_response(user=user, workspaces=workspaces, settings=settings)


@router.get("/me", response_model=MeResponse)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MeResponse:
    """Return the authenticated user's profile, role, and accessible workspaces."""
    workspaces = await list_user_workspaces(db, current_user.id)
    return MeResponse(user=UserRead.model_validate(current_user), workspaces=workspaces)


@router.post("/bootstrap-demo")
async def bootstrap_demo_accounts(
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    """Initialize demo Admin and Marketing Team accounts + isolated workspaces when DEMO_MODE is enabled."""
    if not settings.DEMO_MODE:
        raise AuthorizationError("Demo bootstrap is disabled when DEMO_MODE=false.")
    summary = await bootstrap_demo_auth(db, settings)
    return {
        "status": "ready",
        "demo_mode": True,
        "summary": summary,
    }
