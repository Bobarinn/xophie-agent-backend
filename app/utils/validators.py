"""
Reusable validators and custom Pydantic types for input validation.

This module provides:
- Custom annotated types for common patterns (Email, Phone, etc.)
- Reusable validator functions
- Base model classes with common validation logic
- Sanitization utilities

Usage:
    from app.utils.validators import (
        SanitizedStr,
        EmailStr,
        PhoneE164,
        SafeStr,
        validate_not_empty,
        sanitize_string,
    )
"""

import re
from typing import Annotated, Any, Optional
from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    field_validator,
    ConfigDict,
)
from datetime import date, time
from uuid import UUID

from app.utils.validation_constants import (
    FieldLimits,
    Patterns,
    ErrorMessages,
    SanitizationRules,
)


# =============================================================================
# SANITIZATION FUNCTIONS
# =============================================================================

def sanitize_string(value: Any) -> str:
    """
    Sanitize a string value:
    - Convert to string if not already
    - Strip leading/trailing whitespace
    - Normalize multiple spaces to single space
    - Return empty string for None
    """
    if value is None:
        return ""
    
    if not isinstance(value, str):
        value = str(value)
    
    # Strip whitespace
    value = value.strip()
    
    # Normalize multiple spaces to single space
    if SanitizationRules.NORMALIZE_WHITESPACE:
        value = re.sub(r'\s+', ' ', value)
    
    return value


def sanitize_optional_string(value: Any) -> Optional[str]:
    """
    Sanitize an optional string value.
    Returns None for empty strings after sanitization.
    """
    if value is None:
        return None
    
    sanitized = sanitize_string(value)
    return sanitized if sanitized else None


def sanitize_email(value: Any) -> str:
    """Sanitize and normalize email address."""
    if value is None:
        return ""
    
    email = sanitize_string(value)
    
    if SanitizationRules.LOWERCASE_EMAIL:
        email = email.lower()
    
    return email


def sanitize_phone(value: Any) -> str:
    """Sanitize phone number - remove common formatting characters."""
    if value is None:
        return ""
    
    phone = sanitize_string(value)
    
    # Remove common formatting but keep + and digits
    # This normalizes (555) 123-4567 to 5551234567
    # But preserves +1-555-123-4567 as +15551234567
    cleaned = re.sub(r'[\s\-\.\(\)]', '', phone)
    
    return cleaned


def remove_html_tags(value: str) -> str:
    """Remove HTML tags from a string."""
    return re.sub(r'<[^>]+>', '', value)


def escape_html(value: str) -> str:
    """Escape HTML special characters."""
    return (
        value
        .replace('&', '&amp;')
        .replace('<', '&lt;')
        .replace('>', '&gt;')
        .replace('"', '&quot;')
        .replace("'", '&#x27;')
    )


# =============================================================================
# VALIDATION FUNCTIONS
# =============================================================================

def validate_not_empty(value: str, field_name: str = "Field") -> str:
    """Validate that a string is not empty after trimming."""
    if not value or not value.strip():
        raise ValueError(f"{field_name} cannot be empty")
    return value


def validate_length(
    value: str,
    min_length: int = 0,
    max_length: int = 10000,
    field_name: str = "Field"
) -> str:
    """Validate string length within bounds."""
    length = len(value)
    
    if length < min_length:
        raise ValueError(
            f"{field_name} must be at least {min_length} characters (got {length})"
        )
    
    if length > max_length:
        raise ValueError(
            f"{field_name} must be no more than {max_length} characters (got {length})"
        )
    
    return value


def validate_pattern(
    value: str,
    pattern: str,
    error_message: str = "Invalid format"
) -> str:
    """Validate string matches a regex pattern."""
    if not re.match(pattern, value, re.IGNORECASE):
        raise ValueError(error_message)
    return value


def validate_email(value: str) -> str:
    """Validate email format."""
    email = sanitize_email(value)
    
    if not email:
        raise ValueError(ErrorMessages.REQUIRED)
    
    if len(email) > FieldLimits.EMAIL_MAX:
        raise ValueError(f"Email must be no more than {FieldLimits.EMAIL_MAX} characters")
    
    if not re.match(Patterns.EMAIL, email, re.IGNORECASE):
        raise ValueError(ErrorMessages.INVALID_EMAIL)
    
    return email


def validate_phone_e164(value: str) -> str:
    """Validate phone number in E.164 format."""
    phone = sanitize_phone(value)
    
    if not phone:
        raise ValueError(ErrorMessages.REQUIRED)
    
    if not re.match(Patterns.PHONE_E164, phone):
        raise ValueError(ErrorMessages.INVALID_PHONE)
    
    return phone


def validate_phone_flexible(value: str) -> str:
    """Validate phone number in flexible format."""
    phone = sanitize_phone(value)
    
    if not phone:
        raise ValueError(ErrorMessages.REQUIRED)
    
    # After sanitization, should be mostly digits with optional +
    if not re.match(r'^\+?\d{10,15}$', phone):
        raise ValueError(ErrorMessages.INVALID_PHONE_FLEXIBLE)
    
    return phone


def validate_uuid(value: Any) -> UUID:
    """Validate and convert to UUID."""
    if isinstance(value, UUID):
        return value
    
    if isinstance(value, str):
        try:
            return UUID(value)
        except ValueError:
            raise ValueError(ErrorMessages.INVALID_UUID)
    
    raise ValueError(ErrorMessages.INVALID_UUID)


def validate_date(value: Any) -> date:
    """Validate date format."""
    if isinstance(value, date):
        return value
    
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise ValueError(ErrorMessages.INVALID_DATE)
    
    raise ValueError(ErrorMessages.INVALID_DATE)


def validate_time(value: Any) -> time:
    """Validate time format."""
    if isinstance(value, time):
        return value
    
    if isinstance(value, str):
        try:
            return time.fromisoformat(value)
        except ValueError:
            raise ValueError(ErrorMessages.INVALID_TIME)
    
    raise ValueError(ErrorMessages.INVALID_TIME)


def validate_no_html(value: str, field_name: str = "Field") -> str:
    """Validate that string contains no HTML tags."""
    if re.search(r'<[^>]+>', value):
        raise ValueError(f"{field_name} must not contain HTML tags")
    return value


def validate_allowed_values(
    value: Any,
    allowed: set,
    field_name: str = "Field"
) -> Any:
    """Validate value is in allowed set."""
    if value not in allowed:
        raise ValueError(
            f"{field_name} must be one of: {', '.join(sorted(allowed))}"
        )
    return value


# =============================================================================
# ANNOTATED TYPES (Custom Pydantic Types)
# =============================================================================

# Sanitized string - trims whitespace and normalizes spaces
SanitizedStr = Annotated[str, BeforeValidator(sanitize_string)]

# Optional sanitized string - returns None for empty
OptionalSanitizedStr = Annotated[
    Optional[str],
    BeforeValidator(sanitize_optional_string)
]

# Safe string - no HTML tags allowed
def _validate_safe_str(v: str) -> str:
    v = sanitize_string(v)
    return validate_no_html(v)

SafeStr = Annotated[str, BeforeValidator(_validate_safe_str)]

# Email type with validation
def _validate_email_type(v: Any) -> str:
    if v is None or v == "":
        return ""
    return validate_email(v)

EmailStr = Annotated[str, BeforeValidator(_validate_email_type)]

# Optional email
def _validate_optional_email(v: Any) -> Optional[str]:
    if v is None or v == "":
        return None
    return validate_email(v)

OptionalEmailStr = Annotated[Optional[str], BeforeValidator(_validate_optional_email)]

# Phone in E.164 format
def _validate_phone_e164_type(v: Any) -> str:
    if v is None or v == "":
        return ""
    return validate_phone_e164(v)

PhoneE164 = Annotated[str, BeforeValidator(_validate_phone_e164_type)]

# Optional phone E.164
def _validate_optional_phone_e164(v: Any) -> Optional[str]:
    if v is None or v == "":
        return None
    return validate_phone_e164(v)

OptionalPhoneE164 = Annotated[Optional[str], BeforeValidator(_validate_optional_phone_e164)]

# Flexible phone format
def _validate_phone_flexible_type(v: Any) -> str:
    if v is None or v == "":
        return ""
    return validate_phone_flexible(v)

PhoneFlexible = Annotated[str, BeforeValidator(_validate_phone_flexible_type)]

# Optional flexible phone
def _validate_optional_phone_flexible(v: Any) -> Optional[str]:
    if v is None or v == "":
        return None
    return validate_phone_flexible(v)

OptionalPhoneFlexible = Annotated[Optional[str], BeforeValidator(_validate_optional_phone_flexible)]


# =============================================================================
# FIELD FACTORY FUNCTIONS
# =============================================================================

def name_field(
    min_length: int = FieldLimits.NAME_MIN,
    max_length: int = FieldLimits.NAME_MAX,
    description: str = "Name field",
    example: str = "John Doe",
) -> Any:
    """Create a validated name field."""
    return Field(
        min_length=min_length,
        max_length=max_length,
        description=description,
        examples=[example],
    )


def text_field(
    min_length: int = 0,
    max_length: int = FieldLimits.CONTENT_MAX,
    description: str = "Text content",
) -> Any:
    """Create a validated text field."""
    return Field(
        min_length=min_length,
        max_length=max_length,
        description=description,
    )


def optional_text_field(
    max_length: int = FieldLimits.CONTENT_MAX,
    description: str = "Optional text content",
) -> Any:
    """Create an optional text field."""
    return Field(
        default=None,
        max_length=max_length,
        description=description,
    )


# =============================================================================
# BASE MODEL CLASSES
# =============================================================================

class ValidatedBaseModel(BaseModel):
    """
    Base model with common validation configuration.
    
    Features:
    - Strips whitespace from strings
    - Validates string lengths
    - Forbids extra fields (strict mode)
    """
    
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_default=True,
        extra="forbid",  # Reject unknown fields
        use_enum_values=True,
    )


class PermissiveBaseModel(BaseModel):
    """
    Base model that allows extra fields (for external API responses).
    """
    
    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_default=True,
        extra="ignore",  # Ignore unknown fields
        use_enum_values=True,
    )


# =============================================================================
# COMMON VALIDATOR MIXINS
# =============================================================================

class NameValidatorMixin:
    """Mixin for validating name fields."""
    
    @field_validator('name', 'full_name', 'agent_name', 'office_name', 'provider_name', mode='before', check_fields=False)
    @classmethod
    def validate_name_fields(cls, v: Any) -> str:
        if v is None:
            return ""
        v = sanitize_string(v)
        v = validate_no_html(v, "Name")
        return v


class EmailValidatorMixin:
    """Mixin for validating email fields."""
    
    @field_validator('email', mode='before', check_fields=False)
    @classmethod
    def validate_email_field(cls, v: Any) -> Optional[str]:
        if v is None or v == "":
            return None
        return validate_email(v)


class PhoneValidatorMixin:
    """Mixin for validating phone fields."""
    
    @field_validator('phone', 'phone_number', 'transfer_number', mode='before', check_fields=False)
    @classmethod
    def validate_phone_field(cls, v: Any) -> Optional[str]:
        if v is None or v == "":
            return None
        return validate_phone_e164(v)


class DateTimeValidatorMixin:
    """Mixin for validating date/time fields."""
    
    @field_validator('date', 'appointment_date', 'schedule_date', 'date_of_birth', mode='before', check_fields=False)
    @classmethod
    def validate_date_fields(cls, v: Any) -> Optional[date]:
        if v is None:
            return None
        return validate_date(v)
    
    @field_validator('time', 'appointment_time', 'start_time', 'end_time', mode='before', check_fields=False)
    @classmethod
    def validate_time_fields(cls, v: Any) -> Optional[time]:
        if v is None:
            return None
        return validate_time(v)


class ContentValidatorMixin:
    """Mixin for validating content fields (no HTML)."""
    
    @field_validator('content', 'description', 'notes', 'reason', mode='before', check_fields=False)
    @classmethod
    def validate_content_fields(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        v = sanitize_string(v)
        return validate_no_html(v, "Content")


# =============================================================================
# COMPOSITE VALIDATORS
# =============================================================================

def create_length_validator(
    min_length: int,
    max_length: int,
    field_name: str = "Field"
):
    """Factory for creating length validators."""
    def validator(v: str) -> str:
        if v is None:
            return ""
        v = sanitize_string(v)
        return validate_length(v, min_length, max_length, field_name)
    return validator


def create_pattern_validator(
    pattern: str,
    error_message: str = "Invalid format"
):
    """Factory for creating pattern validators."""
    def validator(v: str) -> str:
        if v is None or v == "":
            return ""
        v = sanitize_string(v)
        return validate_pattern(v, pattern, error_message)
    return validator


def create_enum_validator(allowed: set, field_name: str = "Field"):
    """Factory for creating enum validators."""
    def validator(v: Any) -> Any:
        if v is None:
            return None
        return validate_allowed_values(v, allowed, field_name)
    return validator

