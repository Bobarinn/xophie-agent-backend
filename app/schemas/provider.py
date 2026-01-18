"""Provider schemas with comprehensive validation."""
from pydantic import BaseModel, Field, field_validator, model_validator, ConfigDict
from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from app.utils.validation_constants import FieldLimits
from app.utils.validators import (
    sanitize_string,
    validate_no_html,
)


# =============================================================================
# EMBEDDED SERVICE TYPE FOR PROVIDER RESPONSES
# =============================================================================

class ProviderServiceType(BaseModel):
    """Embedded service type info for provider responses."""
    service_type_id: UUID
    name: str
    duration_minutes: int
    color: Optional[str] = None


# =============================================================================
# PROVIDER SCHEMAS
# =============================================================================

class ProviderBase(BaseModel):
    """
    Base provider schema with validation.
    
    Field Limits:
    - name: 2-100 characters (required)
    - service_type_ids: list of UUIDs referencing service_types table (max 20)
    - working_hours: JSON object with day-based schedule
    
    Note: The legacy 'service_types' text array field is deprecated.
    Use 'service_type_ids' to reference the service_types table.
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(
        min_length=FieldLimits.PROVIDER_NAME_MIN,
        max_length=FieldLimits.PROVIDER_NAME_MAX,
        description="Provider's full name",
        examples=["Dr. John Smith", "Dr. Jane Doe"],
    )
    service_type_ids: List[UUID] = Field(
        default_factory=list,
        description="List of service_type_id UUIDs this provider offers",
        examples=[["550e8400-e29b-41d4-a716-446655440000"]],
    )
    working_hours: Dict[str, Any] = Field(
        description="Working hours by day of week",
        examples=[{
            "monday": {"start": "09:00", "end": "17:00"},
            "tuesday": {"start": "09:00", "end": "17:00"},
        }],
    )
    location_id: UUID = Field(
        description="Location ID for this provider",
    )

    @field_validator('name', mode='before')
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Sanitize and validate provider name."""
        if v is None:
            raise ValueError('name is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('name cannot be empty')
        v = validate_no_html(v, "Provider name")
        if len(v) < FieldLimits.PROVIDER_NAME_MIN:
            raise ValueError(f'name must be at least {FieldLimits.PROVIDER_NAME_MIN} characters')
        if len(v) > FieldLimits.PROVIDER_NAME_MAX:
            raise ValueError(f'name must be no more than {FieldLimits.PROVIDER_NAME_MAX} characters')
        return v

    @field_validator('service_type_ids', mode='before')
    @classmethod
    def validate_service_type_ids(cls, v: List[UUID]) -> List[UUID]:
        """Validate service type IDs list."""
        if v is None:
            return []
        
        if not isinstance(v, list):
            raise ValueError('service_type_ids must be a list')
        
        if len(v) > FieldLimits.SERVICE_TYPES_MAX_COUNT:
            raise ValueError(f'service_type_ids cannot have more than {FieldLimits.SERVICE_TYPES_MAX_COUNT} items')
        
        # Validate each is a valid UUID
        validated_ids = []
        for i, service_type_id in enumerate(v):
            if isinstance(service_type_id, UUID):
                validated_ids.append(service_type_id)
            elif isinstance(service_type_id, str):
                try:
                    validated_ids.append(UUID(service_type_id))
                except ValueError:
                    raise ValueError(f'service_type_ids[{i}] must be a valid UUID')
            else:
                raise ValueError(f'service_type_ids[{i}] must be a UUID')
        
        return validated_ids

    @field_validator('working_hours', mode='before')
    @classmethod
    def validate_working_hours(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate working hours structure.
        
        Expected format:
        {
            "monday": {"start": "09:00", "end": "17:00", "available": true},
            "tuesday": null,  // closed
            ...
        }
        
        Note: We're lenient here to handle existing database data that may have
        various formats. We only validate days that have start/end times defined.
        """
        if v is None:
            raise ValueError('working_hours is required')
        
        if not isinstance(v, dict):
            raise ValueError('working_hours must be an object')
        
        if len(v) == 0:
            raise ValueError('working_hours cannot be empty')
        
        valid_days = {'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'}
        
        for day, hours in v.items():
            day_lower = day.lower()
            if day_lower not in valid_days:
                raise ValueError(f'Invalid day: {day}. Must be one of: {", ".join(sorted(valid_days))}')
            
            # Allow null/None for days the provider doesn't work
            if hours is None:
                continue
            
            if not isinstance(hours, dict):
                raise ValueError(f'working_hours.{day} must be an object or null')
            
            # If start or end is provided, validate the format
            # But don't require them - allows for legacy data with just 'available' field
            import re
            time_pattern = r'^\d{2}:\d{2}$'
            
            if 'start' in hours and hours['start'] is not None:
                if not re.match(time_pattern, str(hours['start'])):
                    raise ValueError(f'working_hours.{day}.start must be in HH:MM format')
            
            if 'end' in hours and hours['end'] is not None:
                if not re.match(time_pattern, str(hours['end'])):
                    raise ValueError(f'working_hours.{day}.end must be in HH:MM format')
        
        return v


class ProviderCreate(ProviderBase):
    """
    Schema for creating a provider. Inherits all validation from ProviderBase.
    
    Optional dentist account creation:
    - If create_dentist_account is True, creates a linked dentist profile
    - Bidirectional link: providers.profile_id <-> profiles.provider_id
    """
    create_dentist_account: bool = Field(
        default=False,
        description="Whether to create a linked dentist user account",
    )
    dentist_email: Optional[str] = Field(
        default=None,
        description="Email for dentist account (required if create_dentist_account is True)",
    )
    dentist_full_name: Optional[str] = Field(
        default=None,
        description="Full name for dentist account (optional, defaults to provider name)",
    )

    @model_validator(mode='after')
    def validate_dentist_account(self):
        """Validate dentist account fields if create_dentist_account is True."""
        if self.create_dentist_account and not self.dentist_email:
            raise ValueError('dentist_email is required when create_dentist_account is True')
        return self


class ProviderUpdate(BaseModel):
    """
    Schema for updating a provider.
    
    All fields are optional. Same validation rules apply.
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.PROVIDER_NAME_MIN,
        max_length=FieldLimits.PROVIDER_NAME_MAX,
    )
    service_type_ids: Optional[List[UUID]] = Field(
        default=None,
        description="List of service_type_id UUIDs",
    )
    working_hours: Optional[Dict[str, Any]] = Field(
        default=None,
    )
    location_id: Optional[UUID] = Field(
        default=None,
        description="Location ID for this provider",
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
        v = validate_no_html(v, "Provider name")
        return v

    @field_validator('service_type_ids', mode='before')
    @classmethod
    def validate_service_type_ids(cls, v: Optional[List[UUID]]) -> Optional[List[UUID]]:
        """Validate service type IDs if provided."""
        if v is None:
            return None
        
        if not isinstance(v, list):
            raise ValueError('service_type_ids must be a list')
        
        if len(v) > FieldLimits.SERVICE_TYPES_MAX_COUNT:
            raise ValueError(f'service_type_ids cannot have more than {FieldLimits.SERVICE_TYPES_MAX_COUNT} items')
        
        validated_ids = []
        for i, service_type_id in enumerate(v):
            if isinstance(service_type_id, UUID):
                validated_ids.append(service_type_id)
            elif isinstance(service_type_id, str):
                try:
                    validated_ids.append(UUID(service_type_id))
                except ValueError:
                    raise ValueError(f'service_type_ids[{i}] must be a valid UUID')
            else:
                raise ValueError(f'service_type_ids[{i}] must be a UUID')
        
        return validated_ids if validated_ids else None

    @field_validator('working_hours', mode='before')
    @classmethod
    def validate_working_hours(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Validate working hours if provided."""
        if v is None:
            return None
        
        if not isinstance(v, dict):
            raise ValueError('working_hours must be an object')
        
        valid_days = {'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'}
        
        for day, hours in v.items():
            day_lower = day.lower()
            if day_lower not in valid_days:
                raise ValueError(f'Invalid day: {day}')
            
            # Allow null/None for days the provider doesn't work
            if hours is None:
                continue
            
            if not isinstance(hours, dict):
                raise ValueError(f'working_hours.{day} must be an object or null')
            
            # Validate time format if start/end provided
            import re
            time_pattern = r'^\d{2}:\d{2}$'
            
            if 'start' in hours and hours['start'] is not None:
                if not re.match(time_pattern, str(hours['start'])):
                    raise ValueError(f'working_hours.{day}.start must be in HH:MM format')
            
            if 'end' in hours and hours['end'] is not None:
                if not re.match(time_pattern, str(hours['end'])):
                    raise ValueError(f'working_hours.{day}.end must be in HH:MM format')
        
        return v


class Provider(BaseModel):
    """
    Provider response schema.
    
    Note: Does not inherit from ProviderBase to avoid input validation on output.
    Includes expanded service_types for convenience.
    """
    model_config = ConfigDict(from_attributes=True)

    provider_id: UUID
    organization_id: UUID
    name: str
    service_type_ids: List[UUID] = Field(default_factory=list)
    service_types: List[ProviderServiceType] = Field(
        default_factory=list,
        description="Expanded service type details (populated from service_types table)",
    )
    # Legacy field for backward compatibility during migration
    service_types_legacy: Optional[List[str]] = Field(
        default=None,
        description="DEPRECATED: Legacy text-based service types. Use service_types instead.",
    )
    working_hours: Dict[str, Any] = Field(default_factory=dict)
    location_id: Optional[UUID] = Field(
        default=None,
        description="Location ID for this provider (may be None during migration)",
    )
    created_at: datetime
