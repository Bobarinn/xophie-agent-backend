"""Phone number schemas."""
from pydantic import BaseModel, field_validator
from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime


class PhoneNumberSearchRequest(BaseModel):
    """Request to search for available phone numbers."""
    country_code: str = "US"  # ISO country code
    area_code: Optional[int] = None
    region: Optional[str] = None  # State/province code (e.g., "CA")
    contains: Optional[str] = None  # Pattern to search for
    phone_number_type: str = "local"  # "local", "toll_free", or "mobile"
    voice_enabled: bool = True
    sms_enabled: bool = False


class AvailablePhoneNumber(BaseModel):
    """Available phone number from Twilio search."""
    phone_number: str
    friendly_name: str
    locality: Optional[str] = None
    region: Optional[str] = None
    postal_code: Optional[str] = None
    capabilities: Dict[str, bool]
    address_requirements: str


class PaginationMeta(BaseModel):
    """Pagination metadata."""
    page: int  # Current page (1-indexed)
    limit: int  # Items per page
    total_count: Optional[int] = None  # Total items available (None if unknown)
    has_next: bool  # Whether there are more pages
    has_previous: bool  # Whether there are previous pages
    total_pages: Optional[int] = None  # Total pages (None if total_count unknown)


class PhoneNumberSearchResponse(BaseModel):
    """Response from phone number search."""
    available_numbers: list[AvailablePhoneNumber]
    count: int  # Number of items in current page
    pagination: PaginationMeta


class PhoneNumberPurchaseRequest(BaseModel):
    """Request to purchase a phone number."""
    phone_number: str  # E.164 format: +1234567890
    agent_id: Optional[str] = None  # Optional: link to specific agent
    country_code: str = "US"
    location_id: Optional[UUID] = None  # Location to associate the number with
    
    @field_validator('phone_number')
    @classmethod
    def validate_phone_number(cls, v: str) -> str:
        """Ensure phone number is in E.164 format."""
        if not v.startswith('+'):
            raise ValueError('Phone number must be in E.164 format (start with +)')
        return v


class PhoneNumberResponse(BaseModel):
    """Phone number response schema."""
    phone_number_id: UUID
    organization_id: UUID
    agent_id: Optional[str]
    location_id: UUID
    phone_number: str
    twilio_phone_number_sid: str
    twilio_trunk_sid: Optional[str]
    country_code: str
    region: Optional[str]
    locality: Optional[str]
    capabilities: Dict[str, Any]
    livekit_inbound_trunk_id: Optional[str]
    livekit_dispatch_rule_id: Optional[str]
    status: str
    monthly_cost: Optional[float]
    purchased_at: datetime
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


