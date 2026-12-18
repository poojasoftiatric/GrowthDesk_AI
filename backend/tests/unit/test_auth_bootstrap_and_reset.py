import uuid
from dataclasses import dataclass
from typing import Any

import pytest

from app.core.config import Settings
from app.core.exceptions import AuthorizationError
from app.core.security import hash_password, verify_password
from app.models.enums import UserRole
from app.models.user import User, Workspace, WorkspaceMember
from app.services import auth_service


@dataclass
class _FakeResult:
    row: Any = None

    def scalar_one_or_none(self) -> Any:
        return self.row


class _FakeAuthSession:
    def __init__(self) -> None:
        self.users: list[User] = []
        self.workspaces: list[Workspace] = []
        self.memberships: list[WorkspaceMember] = []
        self.commits = 0

    def add(self, obj: Any) -> None:
        if isinstance(obj, Workspace):
            obj.id = obj.id or uuid.uuid4()
            self.workspaces.append(obj)
        elif isinstance(obj, User):
            obj.id = obj.id or uuid.uuid4()
            self.users.append(obj)
        elif isinstance(obj, WorkspaceMember):
            obj.id = obj.id or uuid.uuid4()
            self.memberships.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.commits += 1

    async def execute(self, stmt: Any) -> _FakeResult:
        sql = str(stmt)
        params = list(stmt.compile().params.values())
        if "FROM workspaces" in sql:
            slug = params[0]
            return _FakeResult(next((w for w in self.workspaces if w.slug == slug), None))
        if "FROM users" in sql:
            email = params[0]
            return _FakeResult(next((u for u in self.users if u.email == email), None))
        if "FROM workspace_members" in sql:
            ws_id, uid = params[0], params[1]
            return _FakeResult(
                next(
                    (m for m in self.memberships if m.workspace_id == ws_id and m.user_id == uid),
                    None,
                )
            )
        return _FakeResult(None)


@pytest.mark.asyncio
async def test_bootstrap_preserves_existing_passwords_and_restores_roles() -> None:
    db = _FakeAuthSession()
    settings = Settings(
        APP_ENV="development",
        DEMO_MODE=True,
        DEMO_ADMIN_PASSWORD="AdminDemo!2026",
        DEMO_MARKETER_PASSWORD="MarketerDemo!2026",
    )

    first = await auth_service.bootstrap_demo_auth(db, settings)
    assert first["admin_created"] == "true"
    admin = next(u for u in db.users if u.email == settings.DEMO_ADMIN_EMAIL)
    # Simulate an existing admin with an unknown/custom prior password & drifted inactive/role state
    admin.hashed_password = hash_password("CustomOldPassword!99")
    admin.is_active = False
    admin.role = UserRole.MARKETING_TEAM
    for m in db.memberships:
        if m.user_id == admin.id:
            m.role = UserRole.MARKETING_TEAM

    second = await auth_service.bootstrap_demo_auth(db, settings)
    assert second["admin_created"] == "false"
    # Bootstrap preserves existing password, while restoring active & Admin role + workspace membership role
    assert verify_password("CustomOldPassword!99", admin.hashed_password)
    assert admin.is_active is True
    assert admin.role == UserRole.ADMIN
    assert all(m.role == UserRole.ADMIN for m in db.memberships if m.user_id == admin.id)


@pytest.mark.asyncio
async def test_reset_demo_passwords_enforces_local_dev_only_and_updates_hashes() -> None:
    db = _FakeAuthSession()
    dev_settings = Settings(
        APP_ENV="development",
        DEMO_MODE=True,
        DEMO_ADMIN_PASSWORD="AdminDemo!2026",
        DEMO_MARKETER_PASSWORD="MarketerDemo!2026",
    )
    await auth_service.bootstrap_demo_auth(db, dev_settings)

    admin = next(u for u in db.users if u.email == dev_settings.DEMO_ADMIN_EMAIL)
    admin.hashed_password = hash_password("ForgottenPassword!1")
    assert not verify_password("AdminDemo!2026", admin.hashed_password)

    # Blocked outside development or when DEMO_MODE=false
    prod_settings = dev_settings.model_copy(update={"APP_ENV": "production"})
    with pytest.raises(AuthorizationError):
        await auth_service.reset_demo_passwords(db, prod_settings)

    no_demo_settings = dev_settings.model_copy(update={"DEMO_MODE": False})
    with pytest.raises(AuthorizationError):
        await auth_service.reset_demo_passwords(db, no_demo_settings)

    # Succeeds in APP_ENV=development & DEMO_MODE=true
    res = await auth_service.reset_demo_passwords(db, dev_settings)
    assert res["status"] == "passwords_reset"
    assert verify_password("AdminDemo!2026", admin.hashed_password)
