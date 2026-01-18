"""Appointment schemas with comprehensive validation."""
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import date, time, datetime
from typing import Optional
from uuid import UUID

from app.utils.validation_constants import FieldLimits, AllowedValues
from app.utils.validators import (
    sanitize_string,
    validate_date,
    validate_time,
    validate_allowed_values,
)


# =============================================================================
# EMBEDDED SERVICE TYPE FOR APPOINTMENT RESPONSES
# =============================================================================

class AppointmentServiceType(BaseModel):
    """Embedded service type info for appointment responses."""
    service_type_id: UUID
    name: str
    duration_minutes: int
    color: Optional[str] = None
    preparation_instructions: Optional[str] = None


# =============================================================================
# APPOINTMENT SCHEMAS
# =============================================================================

class AppointmentBase(BaseModel):
    """
    Base appointment schema with validation.
    
    Field Limits:
    - patient_id: valid UUID (required)
    - provider_id: valid UUID (required)
    - appointment_date: valid date, not in past (required)
    - appointment_time: valid time (required)
    - service_type_id: valid UUID from service_types table (required)
    - agent_id: optional string
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    patient_id: UUID = Field(
        description="ID of the patient for this appointment",
    )
    provider_id: UUID = Field(
        description="ID of the provider for this appointment",
    )
    appointment_date: date = Field(
        description="Date of the appointment (YYYY-MM-DD)",
        examples=["2024-12-15", "2025-01-20"],
    )
    appointment_time: time = Field(
        description="Time of the appointment (HH:MM:SS or HH:MM)",
        examples=["09:30:00", "14:00"],
    )
    service_type_id: UUID = Field(
        description="UUID of the service type from service_types table",
    )
    location_id: UUID = Field(
        description="Location ID for this appointment",
    )
    agent_id: Optional[str] = Field(
        default=None,
        description="ID of the agent that booked this appointment (if any)",
    )

    @field_validator('appointment_date', mode='before')
    @classmethod
    def validate_appointment_date(cls, v) -> date:
        """Validate appointment date."""
        if v is None:
            raise ValueError('appointment_date is required')
        return validate_date(v)

    @field_validator('appointment_time', mode='before')
    @classmethod
    def validate_appointment_time(cls, v) -> time:
        """Validate appointment time."""
        if v is None:
            raise ValueError('appointment_time is required')
        return validate_time(v)

    @field_validator('service_type_id', mode='before')
    @classmethod
    def validate_service_type_id(cls, v) -> UUID:
        """Validate service type ID."""
        if v is None:
            raise ValueError('service_type_id is required')
        if isinstance(v, UUID):
            return v
        if isinstance(v, str):
            try:
                return UUID(v)
            except ValueError:
                raise ValueError('service_type_id must be a valid UUID')
        raise ValueError('service_type_id must be a valid UUID')

    @field_validator('agent_id', mode='before')
    @classmethod
    def validate_agent_id(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize agent_id if provided."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return sanitize_string(v)


class AppointmentCreate(AppointmentBase):
    """Schema for creating an appointment. Inherits all validation from AppointmentBase."""
    pass


class AppointmentUpdate(BaseModel):
    """
    Schema for updating an appointment.
    
    All fields are optional. Same validation rules apply.
    Additional field:
    - status: one of 'scheduled', 'confirmed', 'completed', 'cancelled', 'no_show'
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    patient_id: Optional[UUID] = Field(
        default=None,
    )
    provider_id: Optional[UUID] = Field(
        default=None,
    )
    appointment_date: Optional[date] = Field(
        default=None,
    )
    appointment_time: Optional[time] = Field(
        default=None,
    )
    service_type_id: Optional[UUID] = Field(
        default=None,
        description="UUID of the service type from service_types table",
    )
    status: Optional[str] = Field(
        default=None,
        description="Appointment status",
        examples=["scheduled", "confirmed", "completed", "cancelled"],
    )
    agent_id: Optional[str] = Field(
        default=None,
    )
    location_id: Optional[UUID] = Field(
        default=None,
        description="Location ID for this appointment",
    )

    @field_validator('appointment_date', mode='before')
    @classmethod
    def validate_appointment_date(cls, v) -> Optional[date]:
        """Validate appointment date if provided."""
        if v is None:
            return None
        return validate_date(v)

    @field_validator('appointment_time', mode='before')
    @classmethod
    def validate_appointment_time(cls, v) -> Optional[time]:
        """Validate appointment time if provided."""
        if v is None:
            return None
        return validate_time(v)

    @field_validator('service_type_id', mode='before')
    @classmethod
    def validate_service_type_id(cls, v) -> Optional[UUID]:
        """Validate service type ID if provided."""
        if v is None:
            return None
        if isinstance(v, UUID):
            return v
        if isinstance(v, str):
            try:
                return UUID(v)
            except ValueError:
                raise ValueError('service_type_id must be a valid UUID')
        raise ValueError('service_type_id must be a valid UUID')

    @field_validator('status', mode='before')
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate appointment status if provided."""
        if v is None:
            return None
        v = sanitize_string(v).lower()
        if not v:
            return None
        return validate_allowed_values(v, AllowedValues.APPOINTMENT_STATUSES, "status")

    @field_validator('agent_id', mode='before')
    @classmethod
    def validate_agent_id(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize agent_id if provided."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return sanitize_string(v)


class Appointment(BaseModel):
    """
    Appointment response schema.
    
    Note: Does not inherit from AppointmentBase to avoid input validation on output.
    Includes expanded service_type for convenience.
    """
    model_config = ConfigDict(from_attributes=True)

    appointment_id: UUID
    organization_id: UUID
    patient_id: UUID
    provider_id: UUID
    appointment_date: date
    appointment_time: time
    service_type_id: Optional[UUID] = None
    service_type: Optional[AppointmentServiceType] = Field(
        default=None,
        description="Expanded service type details (populated from service_types table)",
    )
    # Legacy field for backward compatibility during migration
    service_type_legacy: Optional[str] = Field(
        default=None,
        description="DEPRECATED: Legacy text-based service type. Use service_type instead.",
    )
    agent_id: Optional[str] = None
    location_id: Optional[UUID] = Field(
        default=None,
        description="Location ID for this appointment (may be None during migration)",
    )
    status: str = "scheduled"
    created_at: datetime


# =============================================================================
# EMBEDDED SCHEMAS FOR APPOINTMENT DETAIL VIEW
# =============================================================================

class AppointmentPatient(BaseModel):
    """Embedded patient info for appointment detail response."""
    patient_id: UUID
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    date_of_birth: Optional[date] = None
    address: Optional[str] = None
    insurance_provider: Optional[str] = None
    insurance_id: Optional[str] = None
    notes: Optional[str] = None


class AppointmentCallSummary(BaseModel):
    """Embedded call summary for appointment detail response."""
    call_id: UUID
    from_phone: str
    to_phone: str
    status: str
    started_at: datetime
    ended_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    summary: Optional[str] = None
    has_transcript: bool = False


class AppointmentDetail(BaseModel):
    """
    Extended appointment response with patient and call details.
    
    Used for the single appointment detail endpoint to provide
    all related information in one request.
    """
    model_config = ConfigDict(from_attributes=True)

    # Core appointment fields
    appointment_id: UUID
    organization_id: UUID
    patient_id: UUID
    provider_id: UUID
    appointment_date: date
    appointment_time: time
    service_type_id: Optional[UUID] = None
    service_type: Optional[AppointmentServiceType] = None
    service_type_legacy: Optional[str] = None
    agent_id: Optional[str] = None
    location_id: UUID
    status: str = "scheduled"
    created_at: datetime
    
    # Expanded related entities
    patient: Optional[AppointmentPatient] = Field(
        default=None,
        description="Patient details for this appointment",
    )
    call: Optional[AppointmentCallSummary] = Field(
        default=None,
        description="Call that booked this appointment (if agent_id matches)",
    )
