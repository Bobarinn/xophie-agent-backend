"""Organization schemas with comprehensive validation."""
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import datetime
from typing import Optional
from uuid import UUID
import re

from app.utils.validation_constants import FieldLimits, Patterns, ErrorMessages
from app.utils.validators import (
    sanitize_string,
    sanitize_optional_string,
    validate_no_html,
    validate_length,
    validate_phone_e164,
)


class OrganizationBase(BaseModel):
    """
    Base organization schema with validation.
    
    Field Limits:
    - name: 2-100 characters
    - timezone: max 50 characters (IANA format)
    - transfer_number: E.164 format (optional)
    - logo_url: URL string (optional)
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(
        min_length=FieldLimits.ORG_NAME_MIN,
        max_length=FieldLimits.ORG_NAME_MAX,
        description="Organization name",
        examples=["Smile Dental Clinic", "Family Dentistry"],
    )
    timezone: str = Field(
        default="UTC",
        max_length=FieldLimits.TIMEZONE_MAX,
        description="Timezone in IANA format",
        examples=["America/New_York", "Europe/London", "UTC"],
    )
    transfer_number: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.TRANSFER_NUMBER_MAX,
        description="Phone number for call transfers (E.164 format)",
        examples=["+14155551234", "+442071234567"],
    )
    logo_url: Optional[str] = Field(
        default=None,
        description="Public URL to organization logo",
    )

    @field_validator('name', mode='before')
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Sanitize and validate organization name."""
        if v is None:
            raise ValueError('name is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('name cannot be empty')
        v = validate_no_html(v, "Organization name")
        v = validate_length(v, FieldLimits.ORG_NAME_MIN, FieldLimits.ORG_NAME_MAX, "name")
        return v

    @field_validator('timezone', mode='before')
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        """Validate timezone format."""
        if v is None:
            return "UTC"
        v = sanitize_string(v)
        if not v:
            return "UTC"
        
        # Basic IANA timezone format validation
        if not re.match(Patterns.TIMEZONE, v):
            raise ValueError(ErrorMessages.INVALID_TIMEZONE)
        
        if len(v) > FieldLimits.TIMEZONE_MAX:
            raise ValueError(f'timezone must be no more than {FieldLimits.TIMEZONE_MAX} characters')
        
        return v

    @field_validator('transfer_number', mode='before')
    @classmethod
    def validate_transfer_number(cls, v: Optional[str]) -> Optional[str]:
        """Validate transfer number is in E.164 format if provided."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        v = sanitize_string(v)
        if not v:
            return None
        return validate_phone_e164(v)


class OrganizationCreate(OrganizationBase):
    """
    Schema for creating an organization.
    
    Additional field:
    - full_name: 2-100 characters (optional, owner's name)
    """
    full_name: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.FULL_NAME_MIN,
        max_length=FieldLimits.FULL_NAME_MAX,
        description="Full name of the organization owner",
        examples=["Dr. John Smith"],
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


class OrganizationUpdate(BaseModel):
    """
    Schema for updating an organization.
    
    All fields are optional. Same validation rules apply.
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.ORG_NAME_MIN,
        max_length=FieldLimits.ORG_NAME_MAX,
    )
    timezone: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.TIMEZONE_MAX,
    )
    transfer_number: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.TRANSFER_NUMBER_MAX,
    )
    logo_url: Optional[str] = Field(
        default=None,
    )

    @field_validator('name', mode='before')
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize and validate name if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_no_html(v, "Organization name")
        return v

    @field_validator('timezone', mode='before')
    @classmethod
    def validate_timezone(cls, v: Optional[str]) -> Optional[str]:
        """Validate timezone format if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        if not re.match(Patterns.TIMEZONE, v):
            raise ValueError(ErrorMessages.INVALID_TIMEZONE)
        return v

    @field_validator('transfer_number', mode='before')
    @classmethod
    def validate_transfer_number(cls, v: Optional[str]) -> Optional[str]:
        """Validate transfer number if provided. Empty string clears the value."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None  # Empty string clears the transfer number
        return validate_phone_e164(v)


class Organization(OrganizationBase):
    """Organization response schema."""
    model_config = ConfigDict(from_attributes=True)

    organization_id: UUID
    created_at: datetime
