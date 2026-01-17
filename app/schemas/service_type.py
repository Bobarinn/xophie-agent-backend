"""Service type schemas with validation."""
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import datetime
from typing import Optional
from uuid import UUID
import re


class ServiceTypeBase(BaseModel):
    """
    Base service type schema with validation.
    
    Field Limits:
    - name: 2-100 characters (required)
    - description: max 500 characters (for AI context)
    - duration_minutes: 5-480 minutes (required)
    - color: hex color code like #FF5733 (optional)
    - min_notice_hours: 0-720 hours (30 days max)
    - max_per_day: 1-100 (optional)
    - preparation_instructions: max 1000 characters
    - follow_up_days: 1-365 days (optional)
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(
        min_length=2,
        max_length=100,
        description="Service type name",
        examples=["Cleaning", "Root Canal", "Checkup"],
    )
    description: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Description for AI agent context (max 500 chars)",
        examples=["Regular dental cleaning and polishing, includes plaque removal"],
    )
    duration_minutes: int = Field(
        default=30,
        ge=5,
        le=480,
        description="Service duration in minutes (5-480)",
        examples=[30, 60, 90],
    )
    is_active: bool = Field(
        default=True,
        description="Whether this service type is currently available",
    )
    display_order: int = Field(
        default=0,
        ge=0,
        description="Order for UI display (lower = first)",
    )
    color: Optional[str] = Field(
        default=None,
        max_length=7,
        description="Hex color code for calendar display (e.g., #FF5733)",
        examples=["#4A90D9", "#28A745", "#DC3545"],
    )
    requires_consultation: bool = Field(
        default=False,
        description="Whether initial consultation is required before booking",
    )
    min_notice_hours: int = Field(
        default=0,
        ge=0,
        le=720,  # Max 30 days
        description="Minimum hours in advance required to book (0-720)",
        examples=[0, 24, 48],
    )
    max_per_day: Optional[int] = Field(
        default=None,
        ge=1,
        le=100,
        description="Maximum number of this service per day (optional)",
        examples=[5, 10],
    )
    preparation_instructions: Optional[str] = Field(
        default=None,
        max_length=1000,
        description="Instructions for patient before appointment",
        examples=["Do not eat or drink 2 hours before your appointment"],
    )
    follow_up_days: Optional[int] = Field(
        default=None,
        ge=1,
        le=365,
        description="Suggested days until follow-up appointment",
        examples=[7, 14, 30, 180],
    )
    location_id: UUID = Field(
        description="Location ID for this service type",
    )

    @field_validator('name', mode='before')
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Sanitize and validate name."""
        if v is None:
            raise ValueError('name is required')
        v = v.strip()
        if not v:
            raise ValueError('name cannot be empty')
        if len(v) < 2:
            raise ValueError('name must be at least 2 characters')
        if len(v) > 100:
            raise ValueError('name must be no more than 100 characters')
        # Check for HTML tags
        if re.search(r'<[^>]+>', v):
            raise ValueError('name must not contain HTML tags')
        return v

    @field_validator('description', mode='before')
    @classmethod
    def validate_description(cls, v: Optional[str]) -> Optional[str]:
        """Validate description."""
        if v is None:
            return None
        v = v.strip()
        if not v:
            return None
        if len(v) > 500:
            raise ValueError('description must be no more than 500 characters')
        return v

    @field_validator('color', mode='before')
    @classmethod
    def validate_color(cls, v: Optional[str]) -> Optional[str]:
        """Validate hex color format."""
        if v is None or v == '':
            return None
        v = v.strip().upper()
        if not re.match(r'^#[0-9A-F]{6}$', v):
            raise ValueError('color must be a valid hex code (e.g., #FF5733)')
        return v

    @field_validator('preparation_instructions', mode='before')
    @classmethod
    def validate_preparation_instructions(cls, v: Optional[str]) -> Optional[str]:
        """Validate preparation instructions."""
        if v is None:
            return None
        v = v.strip()
        if not v:
            return None
        if len(v) > 1000:
            raise ValueError('preparation_instructions must be no more than 1000 characters')
        return v


class ServiceTypeCreate(ServiceTypeBase):
    """Schema for creating a service type. Inherits all validation from ServiceTypeBase."""
    pass


class ServiceTypeUpdate(BaseModel):
    """
    Schema for updating a service type.
    All fields are optional.
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=480)
    is_active: Optional[bool] = None
    display_order: Optional[int] = Field(default=None, ge=0)
    color: Optional[str] = Field(default=None, max_length=7)
    requires_consultation: Optional[bool] = None
    min_notice_hours: Optional[int] = Field(default=None, ge=0, le=720)
    max_per_day: Optional[int] = Field(default=None, ge=1, le=100)
    preparation_instructions: Optional[str] = Field(default=None, max_length=1000)
    follow_up_days: Optional[int] = Field(default=None, ge=1, le=365)
    location_id: Optional[UUID] = Field(default=None)

    @field_validator('name', mode='before')
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            return None
        if len(v) < 2:
            raise ValueError('name must be at least 2 characters')
        if re.search(r'<[^>]+>', v):
            raise ValueError('name must not contain HTML tags')
        return v

    @field_validator('color', mode='before')
    @classmethod
    def validate_color(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == '':
            return None
        v = v.strip().upper()
        if not re.match(r'^#[0-9A-F]{6}$', v):
            raise ValueError('color must be a valid hex code (e.g., #FF5733)')
        return v


class ServiceType(BaseModel):
    """Service type response schema."""
    model_config = ConfigDict(from_attributes=True)

    service_type_id: UUID
    organization_id: UUID
    name: str
    description: Optional[str] = None
    duration_minutes: int
    is_active: bool
    display_order: int
    color: Optional[str] = None
    requires_consultation: bool
    min_notice_hours: int
    max_per_day: Optional[int] = None
    preparation_instructions: Optional[str] = None
    follow_up_days: Optional[int] = None
    location_id: UUID
    created_at: datetime
    updated_at: datetime


class ServiceTypeSummary(BaseModel):
    """Simplified service type for dropdowns and lists."""
    model_config = ConfigDict(from_attributes=True)

    service_type_id: UUID
    name: str
    duration_minutes: int
    color: Optional[str] = None
    is_active: bool
    location_id: UUID


class ServiceTypeForAgent(BaseModel):
    """
    Service type schema optimized for AI agent consumption.
    Includes all fields the agent needs for scheduling and patient communication.
    """
    model_config = ConfigDict(from_attributes=True)

    service_type_id: UUID
    name: str
    description: Optional[str] = None
    duration_minutes: int
    requires_consultation: bool
    min_notice_hours: int
    max_per_day: Optional[int] = None
    preparation_instructions: Optional[str] = None
    follow_up_days: Optional[int] = None
    location_id: UUID



