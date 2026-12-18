import re
import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.enums import UserRole

MOBILE_ALLOWED_CHARS_RE = re.compile(r"^[+\d\s().-]+$")
E164_MOBILE_RE = re.compile(r"^\+[1-9]\d{7,14}$")


def normalize_email(value: str) -> str:
    return value.strip().lower()


def normalize_person_name(value: str, field_label: str) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError(f"{field_label} is required.")
    if not any(ch.isalpha() for ch in cleaned):
        raise ValueError(f"{field_label} must contain letters.")
    return cleaned


def normalize_mobile_number(value: str) -> str:
    raw = value.strip()
    if not raw or not MOBILE_ALLOWED_CHARS_RE.match(raw):
        raise ValueError(
            "Enter a valid international mobile number including country code (e.g. +14155550192)."
        )

    if raw.startswith("00"):
        raw = f"+{raw[2:]}"

    if "+" in raw[1:]:
        raise ValueError("Country code '+' sign may only appear at the beginning of the number.")

    digits_and_plus = re.sub(r"[\s().-]+", "", raw)
    if not E164_MOBILE_RE.match(digits_and_plus):
        raise ValueError(
            "Mobile number must be in international format starting with '+' and 8 to 15 digits (e.g. +14155550192)."
        )

    digits = digits_and_plus[1:]
    if len(set(digits)) == 1:
        raise ValueError("Enter a valid mobile number.")

    return digits_and_plus


def validate_strong_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not any(ch.isupper() for ch in password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not any(ch.islower() for ch in password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not any(ch.isdigit() for ch in password):
        raise ValueError("Password must include at least one number.")
    if not any(not ch.isalnum() and not ch.isspace() for ch in password):
        raise ValueError("Password must include at least one special character.")
    return password


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def _clean_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class RegisterRequest(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    mobile_number: str = Field(min_length=8, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @field_validator("first_name")
    @classmethod
    def _validate_first_name(cls, value: str) -> str:
        return normalize_person_name(value, "First name")

    @field_validator("last_name")
    @classmethod
    def _validate_last_name(cls, value: str) -> str:
        return normalize_person_name(value, "Last name")

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("mobile_number")
    @classmethod
    def _validate_mobile_number(cls, value: str) -> str:
        return normalize_mobile_number(value)

    @field_validator("password")
    @classmethod
    def _validate_password(cls, value: str) -> str:
        return validate_strong_password(value)

    @model_validator(mode="after")
    def _validate_password_confirmation(self) -> "RegisterRequest":
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm password do not match.")
        return self


class WorkspaceRead(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None = None
    pinecone_namespace: str
    is_demo: bool
    member_role: UserRole

    model_config = {"from_attributes": True}


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    description: str | None = Field(default=None, max_length=500)


class WorkspaceMemberRead(BaseModel):
    user_id: uuid.UUID
    full_name: str
    first_name: str | None = None
    last_name: str | None = None
    role: UserRole
    is_active: bool
    joined_at: datetime


class UserRead(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    first_name: str | None = None
    last_name: str | None = None
    mobile_number: str | None = None
    role: UserRole
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserRead
    workspaces: list[WorkspaceRead]


class MeResponse(BaseModel):
    user: UserRead
    workspaces: list[WorkspaceRead]
