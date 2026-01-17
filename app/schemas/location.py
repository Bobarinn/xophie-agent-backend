"""Location schemas with validation."""
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import datetime
from typing import Optional, Dict, Any
from uuid import UUID

from app.utils.validation_constants import FieldLimits, Patterns, ErrorMessages
from app.utils.validators import sanitize_string, validate_no_html


class LocationBase(BaseModel):
    """Base location schema with validation."""
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(
        min_length=1,
        max_length=100,
        description="Location name",
        examples=["Main Location", "Downtown Office"],
    )
    address: Optional[str] = Field(default=None, max_length=500)
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=50)
    zip_code: Optional[str] = Field(default=None, max_length=20)
    country: Optional[str] = Field(default="US", max_length=2)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = Field(default=None, max_length=254)
    timezone: str = Field(default="UTC", max_length=FieldLimits.TIMEZONE_MAX)
    is_active: bool = Field(default=True)
    is_default: bool = Field(default=False)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if v is None:
            raise ValueError("name is required")
        v = sanitize_string(v)
        if not v:
            raise ValueError("name cannot be empty")
        v = validate_no_html(v, "Location name")
        return v

    @field_validator("timezone", mode="before")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        if v is None:
            return "UTC"
        v = sanitize_string(v)
        if not v:
            return "UTC"
        import re
        if not re.match(Patterns.TIMEZONE, v):
            raise ValueError(ErrorMessages.INVALID_TIMEZONE)
        return v


class LocationCreate(LocationBase):
    """Schema for creating a location."""
    pass


class LocationUpdate(BaseModel):
    """Schema for updating a location."""
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    address: Optional[str] = Field(default=None, max_length=500)
    city: Optional[str] = Field(default=None, max_length=100)
    state: Optional[str] = Field(default=None, max_length=50)
    zip_code: Optional[str] = Field(default=None, max_length=20)
    country: Optional[str] = Field(default=None, max_length=2)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    email: Optional[str] = Field(default=None, max_length=254)
    timezone: Optional[str] = Field(default=None, max_length=FieldLimits.TIMEZONE_MAX)
    is_active: Optional[bool] = None
    is_default: Optional[bool] = None
    metadata: Optional[Dict[str, Any]] = None

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_no_html(v, "Location name")
        return v

    @field_validator("timezone", mode="before")
    @classmethod
    def validate_timezone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        import re
        if not re.match(Patterns.TIMEZONE, v):
            raise ValueError(ErrorMessages.INVALID_TIMEZONE)
        return v


class Location(BaseModel):
    """Location response schema."""
    model_config = ConfigDict(from_attributes=True)

    location_id: UUID
    organization_id: UUID
    name: str
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip_code: Optional[str] = None
    country: Optional[str] = None
    phone_number: Optional[str] = None
    email: Optional[str] = None
    timezone: str
    is_active: bool
    is_default: bool
    metadata: Dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime

