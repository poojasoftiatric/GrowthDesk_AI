import uuid
from dataclasses import dataclass
from typing import Any

import pytest
from pydantic import ValidationError

from app.core.exceptions import ConflictError, RateLimitError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import verify_password
from app.models.enums import UserRole
from app.models.user import User, Workspace, WorkspaceMember
from app.schemas.auth import RegisterRequest, UserRead, normalize_mobile_number
from app.services import auth_service


@dataclass
class _FakeResult:
    row: Any = None

    def scalar_one_or_none(self) -> Any:
        return self.row


class _FakeRegSession:
    def __init__(self) -> None:
        self.users: list[User] = []
        self.workspaces: list[Workspace] = []
        self.memberships: list[WorkspaceMember] = []

    def add(self, obj: Any) -> None:
        if isinstance(obj, User):
            obj.id = obj.id or uuid.uuid4()
            self.users.append(obj)
        elif isinstance(obj, Workspace):
            obj.id = obj.id or uuid.uuid4()
            self.workspaces.append(obj)
        elif isinstance(obj, WorkspaceMember):
            obj.id = obj.id or uuid.uuid4()
            self.memberships.append(obj)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def rollback(self) -> None:
        return None

    async def refresh(self, _obj: Any) -> None:
        return None

    async def execute(self, stmt: Any) -> _FakeResult:
        sql = str(stmt)
        params = list(stmt.compile().params.values())
        if "FROM users" in sql:
            email_arg = str(params[0]).lower()
            return _FakeResult(next((u for u in self.users if u.email.lower() == email_arg), None))
        return _FakeResult(None)


def test_mobile_number_normalization_and_validation() -> None:
    assert normalize_mobile_number("+1 (415) 555-0192") == "+14155550192"
    assert normalize_mobile_number("0044 20 7946 0958") == "+442079460958"

    for bad in ["4155550192", "+123", "+0123456789", "+1111111111", "abc-1234-5678", "+1+4155550192"]:
        with pytest.raises(ValueError):
            normalize_mobile_number(bad)


def test_register_request_rejects_weak_password_and_mismatch() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(
            first_name="Sarah",
            last_name="Connor",
            email="sarah@example.com",
            mobile_number="+14155550192",
            password="weak",
            confirm_password="weak",
        )

    with pytest.raises(ValidationError):
        RegisterRequest(
            first_name="Sarah",
            last_name="Connor",
            email="sarah@example.com",
            mobile_number="+14155550192",
            password="StrongPassword!1",
            confirm_password="DifferentPassword!1",
        )


def test_rate_limiter_enforces_limit() -> None:
    limiter = SlidingWindowRateLimiter()
    limiter.check("register:1.2.3.4", max_requests=2, window_seconds=60)
    limiter.check("register:1.2.3.4", max_requests=2, window_seconds=60)
    with pytest.raises(RateLimitError) as exc_info:
        limiter.check("register:1.2.3.4", max_requests=2, window_seconds=60)
    assert exc_info.value.status_code == 429
    assert exc_info.value.retry_after_seconds >= 1


@pytest.mark.asyncio
async def test_register_user_creates_isolated_workspace_and_rejects_case_insensitive_duplicate() -> None:
    db = _FakeRegSession()
    payload = RegisterRequest(
        first_name="  Sarah  ",
        last_name=" Connor ",
        email="Sarah.Connor@BrandStudio.COM",
        mobile_number="+1 (415) 555-0192",
        password="StrongPassword!1",
        confirm_password="StrongPassword!1",
    )

    user, workspaces = await auth_service.register_user(db, payload)
    assert user.email == "sarah.connor@brandstudio.com"
    assert user.first_name == "Sarah"
    assert user.last_name == "Connor"
    assert user.full_name == "Sarah Connor"
    assert user.mobile_number == "+14155550192"
    assert user.role == UserRole.MARKETING_TEAM
    assert verify_password("StrongPassword!1", user.hashed_password)

    assert len(workspaces) == 1
    assert workspaces[0].is_demo is False
    assert workspaces[0].member_role == UserRole.ADMIN

    serialized = UserRead.model_validate(
        {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "mobile_number": user.mobile_number,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": "2026-12-18T00:00:00Z",
        }
    ).model_dump()
    assert "hashed_password" not in serialized
    assert "confirm_password" not in serialized

    dup_payload = RegisterRequest(
        first_name="Another",
        last_name="Person",
        email="SARAH.CONNOR@brandstudio.com",
        mobile_number="+14155550199",
        password="StrongPassword!1",
        confirm_password="StrongPassword!1",
    )
    with pytest.raises(ConflictError):
        await auth_service.register_user(db, dup_payload)

