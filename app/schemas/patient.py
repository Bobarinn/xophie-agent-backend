"""Patient schemas with comprehensive validation."""
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import date, datetime
from typing import Optional
from uuid import UUID

from app.utils.validation_constants import FieldLimits, ErrorMessages
from app.utils.validators import (
    sanitize_string,
    validate_no_html,
    validate_email,
    validate_phone_flexible,
    validate_date,
)


class PatientBase(BaseModel):
    """
    Base patient schema with validation.
    
    Field Limits:
    - full_name: 2-100 characters (required)
    - date_of_birth: valid date (required)
    - phone: 10-20 digits (optional, flexible format)
    - email: valid email, max 254 characters (optional)
    - address: max 500 characters (optional)
    - insurance_provider: max 100 characters (optional)
    - insurance_id: max 100 characters (optional)
    - notes: max 2000 characters (optional) - medical notes & preferences
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(
        min_length=FieldLimits.PATIENT_NAME_MIN,
        max_length=FieldLimits.PATIENT_NAME_MAX,
        description="Patient's full name",
        examples=["John Doe", "Jane Smith"],
    )
    date_of_birth: date = Field(
        description="Patient's date of birth (YYYY-MM-DD)",
        examples=["1990-05-15", "1985-12-01"],
    )
    phone: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.PHONE_MIN,
        max_length=FieldLimits.PHONE_MAX,
        description="Patient's phone number",
        examples=["+14155551234", "(415) 555-1234"],
    )
    email: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.EMAIL_MAX,
        description="Patient's email address",
        examples=["patient@example.com"],
    )
    address: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Patient's address",
        examples=["123 Main St, City, State 12345"],
    )
    insurance_provider: Optional[str] = Field(
        default=None,
        max_length=100,
        description="Insurance provider name",
        examples=["Delta Dental", "Cigna", "Aetna"],
    )
    insurance_id: Optional[str] = Field(
        default=None,
        max_length=100,
        description="Insurance ID/policy number",
        examples=["DD123456789"],
    )
    notes: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Medical notes & preferences",
        examples=["Allergic to penicillin. Prefers morning appointments."],
    )
    location_id: UUID = Field(
        description="Location ID for this patient",
    )

    @field_validator('full_name', mode='before')
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        """Sanitize and validate patient name."""
        if v is None:
            raise ValueError('full_name is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('full_name cannot be empty')
        v = validate_no_html(v, "Full name")
        if len(v) < FieldLimits.PATIENT_NAME_MIN:
            raise ValueError(f'full_name must be at least {FieldLimits.PATIENT_NAME_MIN} characters')
        if len(v) > FieldLimits.PATIENT_NAME_MAX:
            raise ValueError(f'full_name must be no more than {FieldLimits.PATIENT_NAME_MAX} characters')
        return v

    @field_validator('date_of_birth', mode='before')
    @classmethod
    def validate_date_of_birth(cls, v) -> date:
        """Validate date of birth."""
        if v is None:
            raise ValueError('date_of_birth is required')
        validated_date = validate_date(v)
        
        # Additional validation: date must be in the past
        if validated_date > date.today():
            raise ValueError('date_of_birth cannot be in the future')
        
        # Reasonable date range (not before 1900)
        if validated_date.year < 1900:
            raise ValueError('date_of_birth must be after 1900')
        
        return validated_date

    @field_validator('phone', mode='before')
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        """Validate phone number if provided."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        v = sanitize_string(v)
        if not v:
            return None
        return validate_phone_flexible(v)

    @field_validator('email', mode='before')
    @classmethod
    def validate_email_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate email if provided."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return validate_email(v)

    @field_validator('address', 'insurance_provider', 'insurance_id', 'notes', mode='before')
    @classmethod
    def validate_optional_text_fields(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize optional text fields."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        v = sanitize_string(v)
        return validate_no_html(v, "Field") if v else None


class PatientCreate(PatientBase):
    """Schema for creating a patient. Inherits all validation from PatientBase."""
    pass


class PatientUpdate(BaseModel):
    """
    Schema for updating a patient.
    
    All fields are optional. Same validation rules apply.
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.PATIENT_NAME_MIN,
        max_length=FieldLimits.PATIENT_NAME_MAX,
    )
    date_of_birth: Optional[date] = Field(
        default=None,
    )
    phone: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.PHONE_MIN,
        max_length=FieldLimits.PHONE_MAX,
    )
    email: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.EMAIL_MAX,
    )
    address: Optional[str] = Field(
        default=None,
        max_length=500,
    )
    insurance_provider: Optional[str] = Field(
        default=None,
        max_length=100,
    )
    insurance_id: Optional[str] = Field(
        default=None,
        max_length=100,
    )
    notes: Optional[str] = Field(
        default=None,
        max_length=2000,
    )
    location_id: Optional[UUID] = Field(
        default=None,
        description="Location ID for this patient",
    )

    @field_validator('full_name', mode='before')
    @classmethod
    def validate_full_name(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize and validate name if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_no_html(v, "Full name")
        return v

    @field_validator('date_of_birth', mode='before')
    @classmethod
    def validate_date_of_birth(cls, v) -> Optional[date]:
        """Validate date if provided."""
        if v is None:
            return None
        validated_date = validate_date(v)
        if validated_date > date.today():
            raise ValueError('date_of_birth cannot be in the future')
        if validated_date.year < 1900:
            raise ValueError('date_of_birth must be after 1900')
        return validated_date

    @field_validator('phone', mode='before')
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        """Validate phone if provided."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        v = sanitize_string(v)
        if not v:
            return None
        return validate_phone_flexible(v)

    @field_validator('email', mode='before')
    @classmethod
    def validate_email_field(cls, v: Optional[str]) -> Optional[str]:
        """Validate email if provided."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return validate_email(v)

    @field_validator('address', 'insurance_provider', 'insurance_id', 'notes', mode='before')
    @classmethod
    def validate_optional_text_fields(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize optional text fields."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        v = sanitize_string(v)
        return validate_no_html(v, "Field") if v else None


class Patient(BaseModel):
    """
    Patient response schema.
    
    Note: Does NOT inherit from PatientBase to avoid applying input validation
    to data returned from the database. Existing data may not pass strict validation.
    """
    model_config = ConfigDict(from_attributes=True)

    patient_id: UUID
    organization_id: UUID
    full_name: str
    date_of_birth: date
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    insurance_provider: Optional[str] = None
    insurance_id: Optional[str] = None
    notes: Optional[str] = None
    location_id: UUID
    created_at: datetime
    updated_at: Optional[datetime] = None
