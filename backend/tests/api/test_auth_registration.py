import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import deps
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.rate_limit import register_rate_limiter
from app.core.security import hash_password
from app.main import app
from app.models.enums import UserRole
from app.models.user import User, Workspace, WorkspaceMember
from app.services import auth_service


class _StatefulAuthDB:
    """In-memory async session stub backing auth registration, login, and workspace guards."""

    def __init__(self) -> None:
        now = datetime.now(UTC)
        self.users: dict[uuid.UUID, User] = {}
        self.workspaces: dict[uuid.UUID, Workspace] = {}
        self.memberships: list[WorkspaceMember] = []

        legacy_id = uuid.uuid4()
        other_ws_id = uuid.uuid4()
        self.users[legacy_id] = User(
            id=legacy_id,
            email="legacy@growthdesk.ai",
            full_name="Legacy Admin",
            first_name=None,
            last_name=None,
            mobile_number=None,
            hashed_password=hash_password("LegacyDemo!2026"),
            role=UserRole.ADMIN,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self.workspaces[other_ws_id] = Workspace(
            id=other_ws_id,
            name="Other Team Workspace",
            slug="other-team-ws",
            description="Private workspace owned by legacy admin",
            pinecone_namespace=f"ws_{other_ws_id.hex}",
            is_demo=False,
            created_at=now,
            updated_at=now,
        )
        self.memberships.append(
            WorkspaceMember(
                id=uuid.uuid4(),
                workspace_id=other_ws_id,
                user_id=legacy_id,
                role=UserRole.ADMIN,
                created_at=now,
            )
        )
        self.legacy_user = self.users[legacy_id]
        self.other_workspace = self.workspaces[other_ws_id]

    def add(self, obj: Any) -> None:
        now = datetime.now(UTC)
        if isinstance(obj, User):
            obj.id = obj.id or uuid.uuid4()
            obj.created_at = obj.created_at or now
            obj.updated_at = obj.updated_at or now
            self.users[obj.id] = obj
        elif isinstance(obj, Workspace):
            obj.id = obj.id or uuid.uuid4()
            obj.created_at = obj.created_at or now
            obj.updated_at = obj.updated_at or now
            self.workspaces[obj.id] = obj
        elif isinstance(obj, WorkspaceMember):
            obj.id = obj.id or uuid.uuid4()
            obj.created_at = obj.created_at or now
            self.memberships.append(obj)

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None

    async def refresh(self, _obj: Any) -> None:
        return None


@pytest.mark.asyncio
async def test_registration_security_validation_isolation_and_rate_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = _StatefulAuthDB()
    cfg = Settings(
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-chars-long",
        AUTH_REGISTER_RATE_LIMIT_MAX=8,
        AUTH_REGISTER_RATE_LIMIT_WINDOW_SECONDS=60,
    )
    register_rate_limiter.reset()

    async def _get_db():
        yield store

    async def _get_user_by_email(_db: Any, email: str) -> User | None:
        norm = email.strip().lower()
        return next((u for u in store.users.values() if u.email.lower() == norm), None)

    async def _get_user_by_id(_db: Any, user_id: uuid.UUID) -> User | None:
        return store.users.get(user_id)

    async def _list_user_workspaces(_db: Any, user_id: uuid.UUID) -> list[Any]:
        from app.schemas.auth import WorkspaceRead

        results = []
        for m in store.memberships:
            if m.user_id == user_id:
                ws = store.workspaces[m.workspace_id]
                results.append(
                    WorkspaceRead(
                        id=ws.id,
                        name=ws.name,
                        slug=ws.slug,
                        description=ws.description,
                        pinecone_namespace=ws.pinecone_namespace,
                        is_demo=ws.is_demo,
                        member_role=m.role,
                    )
                )
        return results

    async def _require_workspace_access_override(x_workspace_id: uuid.UUID):
        return None  # replaced cleanly per deps below

    monkeypatch.setattr(auth_service, "get_user_by_email", _get_user_by_email)
    monkeypatch.setattr(auth_service, "get_user_by_id", _get_user_by_id)
    monkeypatch.setattr(deps, "get_user_by_id", _get_user_by_id)
    monkeypatch.setattr(auth_service, "list_user_workspaces", _list_user_workspaces)

    async def _override_ws_access(
        x_workspace_id: uuid.UUID = deps.Header(..., alias="X-Workspace-Id"),
        current_user: User = deps.Depends(deps.get_current_user),
    ) -> deps.WorkspaceContext:
        ws = store.workspaces.get(x_workspace_id)
        if not ws:
            raise deps.NotFoundError("Workspace not found.")
        member = next(
            (m for m in store.memberships if m.workspace_id == ws.id and m.user_id == current_user.id),
            None,
        )
        if not member:
            raise deps.AuthorizationError("Workspace access denied.")
        return deps.WorkspaceContext(user=current_user, workspace=ws, member_role=member.role)

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[deps.require_workspace_access] = _override_ws_access

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
            # 1. Invalid inputs -> 422
            bad_email = await client.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "Elena",
                    "last_name": "Vance",
                    "email": "not-an-email",
                    "mobile_number": "+14155550192",
                    "password": "StrongPassword!1",
                    "confirm_password": "StrongPassword!1",
                },
            )
            assert bad_email.status_code == 422

            bad_mobile = await client.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "Elena",
                    "last_name": "Vance",
                    "email": "elena@brandstudio.com",
                    "mobile_number": "4155550192",
                    "password": "StrongPassword!1",
                    "confirm_password": "StrongPassword!1",
                },
            )
            assert bad_mobile.status_code == 422

            mismatch = await client.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "Elena",
                    "last_name": "Vance",
                    "email": "elena@brandstudio.com",
                    "mobile_number": "+14155550192",
                    "password": "StrongPassword!1",
                    "confirm_password": "WrongPassword!2",
                },
            )
            assert mismatch.status_code == 422

            weak_pw = await client.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "Elena",
                    "last_name": "Vance",
                    "email": "elena@brandstudio.com",
                    "mobile_number": "+14155550192",
                    "password": "password",
                    "confirm_password": "password",
                },
            )
            assert weak_pw.status_code == 422

            # 2. Successful registration -> 201 Created + isolated workspace + no hashed_password
            ok_res = await client.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "Elena",
                    "last_name": "Vance",
                    "email": "Elena.Vance@BrandStudio.COM",
                    "mobile_number": "+1 (415) 555-0192",
                    "password": "StrongPassword!1",
                    "confirm_password": "StrongPassword!1",
                },
            )
            assert ok_res.status_code == 201
            body = ok_res.json()
            assert body["user"]["email"] == "elena.vance@brandstudio.com"
            assert body["user"]["first_name"] == "Elena"
            assert body["user"]["last_name"] == "Vance"
            assert body["user"]["mobile_number"] == "+14155550192"
            assert "hashed_password" not in body["user"]
            assert "confirm_password" not in body["user"]
            assert len(body["workspaces"]) == 1
            assert body["workspaces"][0]["member_role"] == "admin"

            elena_token = body["access_token"]
            elena_ws_id = body["workspaces"][0]["id"]

            # 3. Duplicate email (case-insensitive) -> 409 Conflict
            dup_res = await client.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "Elena",
                    "last_name": "Two",
                    "email": "elena.vance@brandstudio.com",
                    "mobile_number": "+14155550199",
                    "password": "StrongPassword!1",
                    "confirm_password": "StrongPassword!1",
                },
            )
            assert dup_res.status_code == 409

            # 4. Registered user workspace isolation & least-privilege platform role
            own_ws_res = await client.get(
                "/api/v1/workspaces/current",
                headers={"Authorization": f"Bearer {elena_token}", "X-Workspace-Id": elena_ws_id},
            )
            assert own_ws_res.status_code == 200
            assert own_ws_res.json()["member_role"] == "admin"

            cross_ws_res = await client.get(
                "/api/v1/workspaces/current",
                headers={
                    "Authorization": f"Bearer {elena_token}",
                    "X-Workspace-Id": str(store.other_workspace.id),
                },
            )
            assert cross_ws_res.status_code == 403

            global_ws_create = await client.post(
                "/api/v1/workspaces",
                headers={"Authorization": f"Bearer {elena_token}"},
                json={"name": "Unauthorized Global WS", "slug": "unauth-global-ws"},
            )
            assert global_ws_create.status_code == 403

            # 5. Legacy user login regression (nullable registration fields intact)
            legacy_login = await client.post(
                "/api/v1/auth/login",
                json={"email": "legacy@growthdesk.ai", "password": "LegacyDemo!2026"},
            )
            assert legacy_login.status_code == 200
            legacy_user = legacy_login.json()["user"]
            assert legacy_user["first_name"] is None
            assert legacy_user["last_name"] is None
            assert legacy_user["mobile_number"] is None

            # 6. Rate limiting -> 429 after budget exhausted (attempts 1..8 exhausted across test calls)
            rate_limited = None
            for _ in range(5):
                rate_limited = await client.post(
                    "/api/v1/auth/register",
                    json={
                        "first_name": "Test",
                        "last_name": "Burst",
                        "email": f"burst-{uuid.uuid4().hex[:6]}@example.com",
                        "mobile_number": "+14155550199",
                        "password": "StrongPassword!1",
                        "confirm_password": "StrongPassword!1",
                    },
                )
                if rate_limited.status_code == 429:
                    break
            assert rate_limited is not None and rate_limited.status_code == 429
            assert "Retry-After" in rate_limited.headers
    finally:
        register_rate_limiter.reset()
        app.dependency_overrides.clear()

