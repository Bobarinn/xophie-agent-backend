"""Provider schedule schemas."""
from pydantic import BaseModel, Field, field_validator
from datetime import date, time, datetime
from typing import Optional, List, Literal
from uuid import UUID
from enum import Enum


class TimeOfDay(str, Enum):
    """Time of day periods for filtering availability."""
    MORNING = "morning"      # 06:00 - 12:00
    AFTERNOON = "afternoon"  # 12:00 - 17:00
    EVENING = "evening"      # 17:00 - 21:00
    ANY = "any"              # All times


class AvailableSlotsRequest(BaseModel):
    """
    Request schema for agent to query available appointment slots.
    
    service_type is REQUIRED to determine appointment duration for overlap checking.
    The endpoint returns the earliest available slots matching the criteria.
    """
    organization_id: UUID = Field(..., description="Organization ID (required)")
    location_id: UUID = Field(..., description="Location ID (required)")
    
    # Service filter (REQUIRED for duration-aware slot calculation)
    service_type: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Service type name (REQUIRED) - used to determine appointment duration",
    )
    
    # Provider filter
    provider_id: Optional[UUID] = Field(None, description="Filter to specific provider")
    
    # Date filters
    specific_date: Optional[date] = Field(None, description="Specific date to check (overrides start_date/end_date)")
    start_date: Optional[date] = Field(None, description="Start of date range (defaults to today)")
    end_date: Optional[date] = Field(None, description="End of date range (defaults to start_date + 14 days)")
    
    # Time filters
    time_of_day: Optional[TimeOfDay] = Field(None, description="Filter by time of day: morning, afternoon, evening, any")
    min_time: Optional[time] = Field(None, description="Earliest time to consider (e.g., 09:00)")
    max_time: Optional[time] = Field(None, description="Latest time to consider (e.g., 17:00)")
    
    # Result options
    limit: int = Field(10, ge=1, le=50, description="Maximum number of slots to return (default: 10, max: 50)")
    
    @field_validator('service_type', mode='before')
    @classmethod
    def normalize_service_type(cls, v):
        """Normalize service type to lowercase for matching."""
        if v is None:
            raise ValueError("service_type is required")
        return v.strip().lower()


class AvailableSlot(BaseModel):
    """A single available appointment slot."""
    provider_id: UUID
    provider_name: str
    service_types: List[str]  # All services this provider offers
    slot_date: date
    slot_time: str  # HH:MM format
    datetime_iso: str  # Full ISO datetime for easy parsing
    duration_minutes: int  # Duration of the requested service


class AvailableSlotsResponse(BaseModel):
    """Response containing available appointment slots."""
    slots: List[AvailableSlot]
    total_found: int
    filters_applied: dict
    message: str
    
    # Service type info (from lookup)
    service_type_id: Optional[UUID] = None
    service_type_name: Optional[str] = None
    service_duration_minutes: Optional[int] = None


class ProviderScheduleBlockCreate(BaseModel):
    """Schema for creating a schedule block."""
    
    schedule_date: date
    start_time: time
    end_time: time
    is_blocked: bool = True  # true = blocked, false = explicitly available
    reason: Optional[str] = None


class ProviderScheduleBlockUpdate(BaseModel):
    """Schema for updating a schedule block."""
    
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    is_blocked: Optional[bool] = None
    reason: Optional[str] = None


class ProviderScheduleBlock(BaseModel):
    """Provider schedule block response schema."""
    
    schedule_id: UUID
    provider_id: UUID
    organization_id: UUID
    schedule_date: date
    start_time: time
    end_time: time
    is_blocked: bool
    reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class ProviderScheduleDayResponse(BaseModel):
    """Schedule for a single day with availability."""
    
    schedule_date: date
    working_hours_start: Optional[str] = None  # From provider.working_hours
    working_hours_end: Optional[str] = None
    blocks: List[ProviderScheduleBlock] = []  # All blocks for this day
    available_slots: List[str] = []  # Calculated available time slots


class ProviderScheduleResponse(BaseModel):
    """Provider schedule response for a date range."""
    
    provider_id: UUID
    provider_name: str
    start_date: date
    end_date: date
    days: List[ProviderScheduleDayResponse]
