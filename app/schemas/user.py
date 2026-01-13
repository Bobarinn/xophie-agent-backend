"""User schemas with comprehensive validation."""
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import datetime
from typing import Optional
from uuid import UUID

from app.utils.validation_constants import FieldLimits, AllowedValues
from app.utils.validators import (
    sanitize_string,
    validate_no_html,
    validate_email,
    validate_allowed_values,
)


class UserProfile(BaseModel):
    """User profile schema."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: Optional[UUID] = None
    full_name: Optional[str] = None
    email: Optional[str] = None
    role: str
    avatar_url: Optional[str] = None
    created_at: datetime


class UserInviteRequest(BaseModel):
    """
    Schema for inviting a user.
    
    Field Limits:
    - email: valid email, max 254 characters (required)
    - role: one of 'owner', 'admin', 'receptionist' (required)
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(
        max_length=FieldLimits.EMAIL_MAX,
        description="Email address to send invitation to",
        examples=["newuser@example.com"],
    )
    role: str = Field(
        description="Role to assign to the invited user",
        examples=["admin", "receptionist"],
    )

    @field_validator('email', mode='before')
    @classmethod
    def validate_email_field(cls, v: str) -> str:
        """Validate email address."""
        if v is None:
            raise ValueError('email is required')
        return validate_email(v)

    @field_validator('role', mode='before')
    @classmethod
    def validate_role(cls, v: str) -> str:
        """Validate role is allowed."""
        if v is None:
            raise ValueError('role is required')
        v = sanitize_string(v).lower()
        return validate_allowed_values(v, AllowedValues.USER_ROLES, "role")


class UserRoleUpdate(BaseModel):
    """
    Schema for updating user role.
    
    Field:
    - role: one of 'owner', 'admin', 'receptionist' (required)
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    role: str = Field(
        description="New role to assign",
        examples=["admin", "receptionist"],
    )

    @field_validator('role', mode='before')
    @classmethod
    def validate_role(cls, v: str) -> str:
        """Validate role is allowed."""
        if v is None:
            raise ValueError('role is required')
        v = sanitize_string(v).lower()
        return validate_allowed_values(v, AllowedValues.USER_ROLES, "role")


class UserListResponse(BaseModel):
    """User list response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: Optional[str] = None
    role: str
    email: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: datetime


class ProfileCreate(BaseModel):
    """
    Schema for creating/updating user profile.
    
    Field Limits:
    - full_name: 2-100 characters (optional)
    - avatar_url: URL string (optional)
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.FULL_NAME_MIN,
        max_length=FieldLimits.FULL_NAME_MAX,
        description="User's full name",
        examples=["John Doe"],
    )
    avatar_url: Optional[str] = Field(
        default=None,
        description="URL to user's avatar image",
    )

    @field_validator('full_name', mode='before')
    @classmethod
    def validate_full_name(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize and validate full name if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_no_html(v, "Full name")
        return v


class ProfileResponse(BaseModel):
    """Profile response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: Optional[UUID] = None
    full_name: Optional[str] = None
    role: str
    email: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: datetime
