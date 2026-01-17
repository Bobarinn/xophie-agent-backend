"""Call schemas with comprehensive validation."""
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import datetime
from typing import Optional, Dict, Any, List
from uuid import UUID

from app.utils.validation_constants import FieldLimits, AllowedValues
from app.utils.validators import (
    sanitize_string,
    validate_no_html,
    validate_allowed_values,
)


class CallBase(BaseModel):
    """
    Base call schema with validation.
    
    Field Limits:
    - agent_id: required string
    - livekit_room_name: max 200 characters
    - from_phone: phone number
    - to_phone: phone number
    - sip_call_id: max 200 characters (optional)
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    agent_id: str = Field(
        description="ID of the agent handling this call",
    )
    livekit_room_name: str = Field(
        max_length=FieldLimits.ROOM_NAME_MAX,
        description="LiveKit room name for this call",
    )
    from_phone: str = Field(
        max_length=FieldLimits.PHONE_MAX,
        description="Caller's phone number",
    )
    to_phone: str = Field(
        max_length=FieldLimits.PHONE_MAX,
        description="Called phone number (dental office)",
    )
    sip_call_id: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.SIP_CALL_ID_MAX,
        description="SIP call ID for tracking",
    )
    location_id: UUID = Field(
        description="Location ID for this call",
    )

    @field_validator('agent_id', mode='before')
    @classmethod
    def validate_agent_id(cls, v: str) -> str:
        """Sanitize agent_id."""
        if v is None:
            raise ValueError('agent_id is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('agent_id cannot be empty')
        return v

    @field_validator('livekit_room_name', mode='before')
    @classmethod
    def validate_room_name(cls, v: str) -> str:
        """Sanitize room name."""
        if v is None:
            raise ValueError('livekit_room_name is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('livekit_room_name cannot be empty')
        if len(v) > FieldLimits.ROOM_NAME_MAX:
            raise ValueError(f'livekit_room_name must be no more than {FieldLimits.ROOM_NAME_MAX} characters')
        return v

    @field_validator('from_phone', 'to_phone', mode='before')
    @classmethod
    def validate_phone(cls, v: str) -> str:
        """Sanitize phone numbers."""
        if v is None:
            raise ValueError('phone number is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('phone number cannot be empty')
        return v

    @field_validator('sip_call_id', mode='before')
    @classmethod
    def validate_sip_call_id(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize SIP call ID if provided."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        v = sanitize_string(v)
        if len(v) > FieldLimits.SIP_CALL_ID_MAX:
            raise ValueError(f'sip_call_id must be no more than {FieldLimits.SIP_CALL_ID_MAX} characters')
        return v


class CallCreate(CallBase):
    """Schema for creating a call. Inherits all validation from CallBase."""
    pass


class CallCreateFromAgentRequest(BaseModel):
    """
    Request from LiveKit agent to create a call record.
    
    Field Limits:
    - agent_id: required string
    - organization_id: valid UUID string
    - call_started_at: ISO format datetime string
    - room_name: max 200 characters
    - called_number: phone number (optional)
    - sip_call_id: max 200 characters (optional)
    """
    model_config = ConfigDict(str_strip_whitespace=True)
    
    agent_id: str = Field(
        description="ID of the agent handling this call",
    )
    organization_id: str = Field(
        description="Organization ID for this call",
    )
    call_started_at: str = Field(
        description="ISO format datetime when call started",
        examples=["2024-12-15T10:30:00Z"],
    )
    room_name: str = Field(
        max_length=FieldLimits.ROOM_NAME_MAX,
        description="LiveKit room name",
    )
    called_number: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.PHONE_MAX,
        description="The phone number that was called",
    )
    to_phone: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.PHONE_MAX,
        description="Deprecated: use called_number instead",
    )
    sip_call_id: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.SIP_CALL_ID_MAX,
    )
    location_id: Optional[str] = Field(
        default=None,
        description="Optional location ID (if known)",
    )

    @field_validator('agent_id', 'organization_id', mode='before')
    @classmethod
    def validate_required_strings(cls, v: str) -> str:
        """Sanitize required string fields."""
        if v is None:
            raise ValueError('field is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('field cannot be empty')
        return v

    @field_validator('room_name', mode='before')
    @classmethod
    def validate_room_name(cls, v: str) -> str:
        """Sanitize room name."""
        if v is None:
            raise ValueError('room_name is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('room_name cannot be empty')
        return v


class CallUpdate(BaseModel):
    """
    Schema for updating a call.
    
    Field Limits:
    - status: one of 'in_progress', 'completed', 'failed', 'missed'
    - duration_seconds: non-negative integer
    - summary: max 10000 characters
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    status: Optional[str] = Field(
        default=None,
        description="Call status",
        examples=["completed", "failed"],
    )
    ended_at: Optional[datetime] = Field(
        default=None,
    )
    duration_seconds: Optional[int] = Field(
        default=None,
        ge=0,
        description="Call duration in seconds",
    )
    audio_recording_url: Optional[str] = Field(
        default=None,
    )
    summary: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.CONTENT_MAX,
        description="Call summary text",
    )
    notes: Optional[Dict[str, Any]] = Field(
        default=None,
    )
    location_id: Optional[UUID] = Field(
        default=None,
        description="Location ID for this call",
    )

    @field_validator('status', mode='before')
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        """Validate call status if provided."""
        if v is None:
            return None
        v = sanitize_string(v).lower()
        if not v:
            return None
        return validate_allowed_values(v, AllowedValues.CALL_STATUSES, "status")

    @field_validator('summary', mode='before')
    @classmethod
    def validate_summary(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize summary if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_no_html(v, "Summary")
        return v


class Call(CallBase):
    """Call response schema."""
    model_config = ConfigDict(from_attributes=True)

    call_id: UUID
    organization_id: UUID
    status: str = "in_progress"
    started_at: datetime
    ended_at: Optional[datetime] = None
    duration_seconds: Optional[int] = None
    rough_transcript_id: Optional[UUID] = None
    final_transcript_id: Optional[UUID] = None
    audio_recording_url: Optional[str] = None
    summary: Optional[str] = None
    notes: Optional[Dict[str, Any]] = None
    location_id: UUID
    created_at: datetime


class CallTranscriptBase(BaseModel):
    """Base call transcript schema."""
    model_config = ConfigDict(str_strip_whitespace=True)

    transcript_type: str = Field(
        description="Type of transcript: 'rough' or 'final'",
    )
    provider: str = Field(
        description="Transcription provider",
        examples=["deepgram-realtime", "deepgram-batch"],
    )
    content: Dict[str, Any] = Field(
        description="Transcript content as JSON",
    )
    confidence: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Confidence score (0-1)",
    )


class CallTranscriptCreate(CallTranscriptBase):
    """Schema for creating a call transcript."""
    call_id: UUID


class CallTranscript(CallTranscriptBase):
    """Call transcript response schema."""
    model_config = ConfigDict(from_attributes=True)

    transcript_id: UUID
    call_id: UUID
    organization_id: UUID
    created_at: datetime


class CallEventCreate(BaseModel):
    """Schema for creating a call event."""
    model_config = ConfigDict(str_strip_whitespace=True)

    call_id: UUID
    event_type: str = Field(
        max_length=100,
        description="Type of event",
    )
    payload: Optional[Dict[str, Any]] = Field(
        default=None,
    )

    @field_validator('event_type', mode='before')
    @classmethod
    def validate_event_type(cls, v: str) -> str:
        """Sanitize event type."""
        if v is None:
            raise ValueError('event_type is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('event_type cannot be empty')
        return v


class CallEvent(BaseModel):
    """Call event response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    call_id: UUID
    organization_id: UUID
    event_type: str
    payload: Optional[Dict[str, Any]] = None
    created_at: datetime


class TranscriptItem(BaseModel):
    """
    Individual transcript item from agent.
    
    Field Limits:
    - speaker: "user" or "agent"
    - text: the spoken text
    - role: "user" or "assistant"
    """
    model_config = ConfigDict(str_strip_whitespace=True)
    
    speaker: str = Field(
        description="Who spoke: 'user' or 'agent'",
    )
    text: str = Field(
        description="The spoken text",
    )
    timestamp: str = Field(
        description="ISO format datetime",
    )
    role: str = Field(
        description="Role: 'user' or 'assistant'",
    )

    @field_validator('speaker', mode='before')
    @classmethod
    def validate_speaker(cls, v: str) -> str:
        """Validate speaker value."""
        if v is None:
            raise ValueError('speaker is required')
        v = sanitize_string(v).lower()
        if v not in {'user', 'agent'}:
            raise ValueError('speaker must be "user" or "agent"')
        return v

    @field_validator('role', mode='before')
    @classmethod
    def validate_role(cls, v: str) -> str:
        """Validate role value."""
        if v is None:
            raise ValueError('role is required')
        v = sanitize_string(v).lower()
        if v not in {'user', 'assistant'}:
            raise ValueError('role must be "user" or "assistant"')
        return v


class FullTranscriptRequest(BaseModel):
    """
    Request from LiveKit agent to save full rough transcript.
    
    Field Limits:
    - room_name: max 200 characters
    - transcripts: list of TranscriptItem
    - total_turns: non-negative integer
    """
    model_config = ConfigDict(str_strip_whitespace=True)
    
    room_name: str = Field(
        max_length=FieldLimits.ROOM_NAME_MAX,
    )
    agent_id: str = Field(
        description="Agent ID",
    )
    organization_id: str = Field(
        description="Organization ID",
    )
    transcripts: List[TranscriptItem] = Field(
        description="List of transcript items",
    )
    call_ended_at: str = Field(
        description="ISO format datetime when call ended",
    )
    total_turns: int = Field(
        ge=0,
        description="Total number of conversation turns",
    )

    @field_validator('room_name', 'agent_id', 'organization_id', mode='before')
    @classmethod
    def validate_required_strings(cls, v: str) -> str:
        """Sanitize required string fields."""
        if v is None:
            raise ValueError('field is required')
        v = sanitize_string(v)
        if not v:
            raise ValueError('field cannot be empty')
        return v
