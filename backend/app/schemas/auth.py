"""Pydantic schemas for authentication, MFA, users, organizations, and RBAC."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    organization_name: str = Field(min_length=2, max_length=150)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str | None = None
    all_sessions: bool = False


class MfaChallengeVerifyRequest(BaseModel):
    challenge_token: str = Field(min_length=16, max_length=1024)
    code: str = Field(min_length=6, max_length=20)


class MfaConfirmRequest(BaseModel):
    code: str = Field(min_length=6, max_length=10)


class MfaDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=20)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)


class EmailVerifyRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class UpdateProfileRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    avatar_url: str | None = Field(default=None, max_length=500)


class CreateOrganizationRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=500)


class UpdateOrganizationRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=500)
    retention_days: int | None = Field(default=None, ge=1, le=3650)


class InviteMemberRequest(BaseModel):
    email: EmailStr
    role: str = Field(min_length=2, max_length=64)
    full_name: str | None = Field(default=None, max_length=150)


class UpdateUserRoleRequest(BaseModel):
    role: str = Field(min_length=2, max_length=64)


class OrganizationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: str | None = None
    storage_quota_bytes: int
    retention_days: int
    role: str | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_email_verified: bool
    is_superadmin: bool
    mfa_enabled: bool
    avatar_url: str | None = None
    last_login_at: datetime | None = None
    created_at: datetime


class MeResponse(BaseModel):
    user: UserResponse
    organization: OrganizationSummary | None = None
    role: str | None = None
    permissions: list[str] = Field(default_factory=list)
    organizations: list[OrganizationSummary] = Field(default_factory=list)


class TokenPairResponse(BaseModel):
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int = 0
    mfa_required: bool = False
    challenge_token: str | None = None
    user: UserResponse | None = None
    organization_id: uuid.UUID | None = None
    role: str | None = None
    permissions: list[str] = Field(default_factory=list)


class MfaEnrollResponse(BaseModel):
    secret: str
    provisioning_uri: str
    recovery_codes: list[str]


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ip_address: str | None = None
    user_agent: str | None = None
    last_active_at: datetime
    expires_at: datetime
    created_at: datetime
    is_revoked: bool


class RoleResponse(BaseModel):
    id: uuid.UUID
    name: str
    display_name: str
    description: str | None = None
    is_system: bool
    permissions: list[str] = Field(default_factory=list)


class AdminUserResponse(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_email_verified: bool
    mfa_enabled: bool
    role: str
    membership_active: bool
    last_login_at: datetime | None = None
    created_at: datetime
