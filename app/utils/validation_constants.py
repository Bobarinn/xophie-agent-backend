"""
Centralized validation constants for the entire application.

This module defines all field length limits, regex patterns, and validation
constants used throughout the project. Update these values to change
validation rules globally.

Usage:
    from app.utils.validation_constants import FieldLimits, Patterns, ErrorMessages
"""

import re
from enum import Enum


class FieldLimits:
    """Field length and size limits for all entities."""
    
    # ==========================================================================
    # GENERAL STRING LIMITS
    # ==========================================================================
    
    # Short strings (names, titles)
    NAME_MIN = 1
    NAME_MAX = 100
    
    # Medium strings (descriptions, topics)
    DESCRIPTION_MIN = 0
    DESCRIPTION_MAX = 500
    
    # Long text (content, prompts)
    CONTENT_MIN = 1
    CONTENT_MAX = 10000
    
    # Very long text (documents, transcripts)
    DOCUMENT_MAX = 1_000_000  # 1MB text limit
    
    # ==========================================================================
    # AGENT LIMITS
    # ==========================================================================
    
    AGENT_NAME_MIN = 1
    AGENT_NAME_MAX = 100
    OFFICE_NAME_MIN = 1
    OFFICE_NAME_MAX = 100
    SYSTEM_PROMPT_MIN = 10
    SYSTEM_PROMPT_MAX = 500  # ~2 paragraphs, controls token usage
    FIRST_MESSAGE_MIN = 5
    FIRST_MESSAGE_MAX = 200  # Short greeting
    VOICE_ID_MAX = 100
    
    # ==========================================================================
    # ORGANIZATION LIMITS
    # ==========================================================================
    
    ORG_NAME_MIN = 2
    ORG_NAME_MAX = 100
    TIMEZONE_MAX = 50
    TRANSFER_NUMBER_MAX = 20  # E.164 format max length
    
    # ==========================================================================
    # USER/PROFILE LIMITS
    # ==========================================================================
    
    FULL_NAME_MIN = 2
    FULL_NAME_MAX = 100
    EMAIL_MAX = 254  # RFC 5321
    PASSWORD_MIN = 8
    PASSWORD_MAX = 128
    
    # ==========================================================================
    # PATIENT LIMITS
    # ==========================================================================
    
    PATIENT_NAME_MIN = 2
    PATIENT_NAME_MAX = 100
    PHONE_MIN = 10
    PHONE_MAX = 20
    NOTES_MAX = 2000
    
    # ==========================================================================
    # PROVIDER LIMITS
    # ==========================================================================
    
    PROVIDER_NAME_MIN = 2
    PROVIDER_NAME_MAX = 100
    SERVICE_TYPE_MAX = 50
    SERVICE_TYPES_MAX_COUNT = 20
    
    # ==========================================================================
    # APPOINTMENT LIMITS
    # ==========================================================================
    
    SERVICE_TYPE_MIN = 1
    APPOINTMENT_SERVICE_TYPE_MAX = 100
    APPOINTMENT_NOTES_MAX = 1000
    
    # ==========================================================================
    # KNOWLEDGE BASE LIMITS
    # ==========================================================================
    
    KB_TOPIC_MIN = 1
    KB_TOPIC_MAX = 200
    KB_CONTENT_MIN = 10
    KB_CONTENT_MAX = 50000
    KB_FILE_NAME_MAX = 255
    KB_SEARCH_QUERY_MIN = 2
    KB_SEARCH_QUERY_MAX = 1000
    
    # ==========================================================================
    # CALL LIMITS
    # ==========================================================================
    
    ROOM_NAME_MAX = 200
    SIP_CALL_ID_MAX = 200
    
    # ==========================================================================
    # FILE UPLOAD LIMITS (in bytes)
    # ==========================================================================
    
    LOGO_MAX_SIZE = 10 * 1024 * 1024  # 10MB
    AVATAR_MAX_SIZE = 10 * 1024 * 1024  # 10MB
    DOCUMENT_MAX_SIZE = 10 * 1024 * 1024  # 10MB
    
    # ==========================================================================
    # PAGINATION LIMITS
    # ==========================================================================
    
    PAGE_MIN = 1
    PAGE_SIZE_MIN = 1
    PAGE_SIZE_MAX = 100
    PAGE_SIZE_DEFAULT = 20
    
    # ==========================================================================
    # SEARCH/FILTER LIMITS
    # ==========================================================================
    
    SEARCH_QUERY_MIN = 1
    SEARCH_QUERY_MAX = 200
    AREA_CODE_DIGITS = 3
    REGION_CODE_MAX = 10


class Patterns:
    """Regex patterns for field validation."""
    
    # Email pattern (RFC 5322 simplified)
    EMAIL = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    
    # Phone number in E.164 format: +[country code][number]
    PHONE_E164 = r'^\+[1-9]\d{1,14}$'
    
    # Phone number (flexible - allows various formats)
    PHONE_FLEXIBLE = r'^[\+]?[(]?[0-9]{1,3}[)]?[-\s\.]?[(]?[0-9]{1,4}[)]?[-\s\.]?[0-9]{1,4}[-\s\.]?[0-9]{1,9}$'
    
    # UUID v4 pattern
    UUID = r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
    
    # Slug pattern (lowercase, hyphens, alphanumeric)
    SLUG = r'^[a-z0-9]+(?:-[a-z0-9]+)*$'
    
    # Agent ID pattern
    AGENT_ID = r'^[a-z0-9-]+$'
    
    # Voice ID pattern (alphanumeric with underscores/hyphens)
    VOICE_ID = r'^[a-zA-Z0-9_-]+$'
    
    # Timezone pattern (IANA format)
    TIMEZONE = r'^[A-Za-z]+(/[A-Za-z_]+)*$'
    
    # Date format (YYYY-MM-DD)
    DATE_ISO = r'^\d{4}-\d{2}-\d{2}$'
    
    # Time format (HH:MM or HH:MM:SS)
    TIME_ISO = r'^\d{2}:\d{2}(:\d{2})?$'
    
    # Country code (2-letter ISO)
    COUNTRY_CODE = r'^[A-Z]{2}$'
    
    # Region/State code (2-3 letters)
    REGION_CODE = r'^[A-Z]{2,3}$'
    
    # Area code (3 digits for US/Canada)
    AREA_CODE = r'^\d{3}$'
    
    # Safe string pattern (no HTML/script tags)
    SAFE_STRING = r'^[^<>]*$'
    
    # Alphanumeric with spaces and basic punctuation
    ALPHANUMERIC_EXTENDED = r'^[a-zA-Z0-9\s\-_.,\'\"!?@#$%&*()+=:;/\\]+$'
    
    @classmethod
    def compile(cls, pattern: str) -> re.Pattern:
        """Compile a pattern for reuse."""
        return re.compile(pattern, re.IGNORECASE)


class ErrorMessages:
    """Standardized error messages for validation failures."""
    
    # Generic messages
    REQUIRED = "This field is required"
    INVALID_FORMAT = "Invalid format"
    TOO_SHORT = "Must be at least {min} characters"
    TOO_LONG = "Must be no more than {max} characters"
    OUT_OF_RANGE = "Value must be between {min} and {max}"
    
    # Specific field messages
    INVALID_EMAIL = "Invalid email address format"
    INVALID_PHONE = "Invalid phone number. Use E.164 format (e.g., +1234567890)"
    INVALID_PHONE_FLEXIBLE = "Invalid phone number format"
    INVALID_UUID = "Invalid UUID format"
    INVALID_DATE = "Invalid date format. Use YYYY-MM-DD"
    INVALID_TIME = "Invalid time format. Use HH:MM or HH:MM:SS"
    INVALID_TIMEZONE = "Invalid timezone. Use IANA format (e.g., America/New_York)"
    INVALID_COUNTRY_CODE = "Invalid country code. Use 2-letter ISO code (e.g., US)"
    INVALID_REGION_CODE = "Invalid region/state code"
    
    # Content validation
    CONTAINS_HTML = "HTML tags are not allowed"
    EMPTY_AFTER_TRIM = "Field cannot be empty or contain only whitespace"
    INVALID_CHARACTERS = "Contains invalid characters"
    
    # Business logic
    DUPLICATE_ENTRY = "This entry already exists"
    NOT_FOUND = "Resource not found"
    UNAUTHORIZED = "You are not authorized to perform this action"
    
    # File validation
    FILE_TOO_LARGE = "File size exceeds maximum limit of {max_mb}MB"
    INVALID_FILE_TYPE = "Invalid file type. Allowed: {allowed}"
    FILE_EMPTY = "File is empty"
    
    @classmethod
    def format(cls, message: str, **kwargs) -> str:
        """Format a message with dynamic values."""
        return message.format(**kwargs)


class AllowedValues:
    """Enum-like allowed values for various fields."""
    
    # User roles
    USER_ROLES = {"owner", "admin", "receptionist"}
    
    # Appointment statuses
    APPOINTMENT_STATUSES = {"scheduled", "confirmed", "completed", "cancelled", "no_show"}
    
    # Call statuses
    CALL_STATUSES = {"in_progress", "completed", "failed", "missed"}
    
    # Phone number statuses
    PHONE_NUMBER_STATUSES = {"active", "inactive", "pending", "released"}
    
    # Knowledge base document types
    KB_DOCUMENT_TYPES = {"file", "text"}
    
    # Knowledge base file types
    KB_FILE_TYPES = {"pdf", "docx", "doc", "txt"}
    
    # Image file types
    IMAGE_FILE_TYPES = {"png", "jpg", "jpeg", "gif", "webp", "svg"}
    
    # Query expansion methods
    QUERY_EXPANSION_METHODS = {"multi_query", "hyde"}
    
    # Answer models
    ANSWER_MODELS = {"gpt-4o-mini", "gpt-4o", "gpt-4-turbo", "gpt-3.5-turbo"}
    
    # Timezones (common ones - full list should use pytz)
    COMMON_TIMEZONES = {
        "UTC",
        "America/New_York",
        "America/Chicago",
        "America/Denver",
        "America/Los_Angeles",
        "America/Phoenix",
        "America/Anchorage",
        "Pacific/Honolulu",
        "Europe/London",
        "Europe/Paris",
        "Asia/Tokyo",
        "Asia/Shanghai",
        "Australia/Sydney",
    }


class SanitizationRules:
    """Rules for sanitizing input data."""
    
    # Characters to strip from strings
    STRIP_CHARS = " \t\n\r\x0b\x0c"
    
    # Maximum consecutive spaces allowed
    MAX_CONSECUTIVE_SPACES = 2
    
    # Replace patterns
    NORMALIZE_WHITESPACE = True
    TRIM_STRINGS = True
    LOWERCASE_EMAIL = True
    UPPERCASE_COUNTRY_CODE = True



