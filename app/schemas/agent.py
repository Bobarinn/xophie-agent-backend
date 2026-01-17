"""Agent schemas with comprehensive validation."""
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import datetime
from typing import Optional
from uuid import UUID

from app.utils.validation_constants import FieldLimits, ErrorMessages, AllowedValues
from app.utils.validators import (
    sanitize_string,
    validate_no_html,
    validate_length,
)


class AgentBase(BaseModel):
    """
    Base agent schema with validation.
    
    Field Limits:
    - agent_name: 1-100 characters
    - office_name: 1-100 characters  
    - system_prompt: 10-500 characters (~2 paragraphs max for token efficiency)
    - first_message: 5-200 characters (short greeting)
    - voice_id: max 100 characters (optional)
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    agent_name: str = Field(
        default="Assistant",
        min_length=FieldLimits.AGENT_NAME_MIN,
        max_length=FieldLimits.AGENT_NAME_MAX,
        description="Display name for the agent",
        examples=["Dental Assistant", "Office Helper"],
    )
    office_name: str = Field(
        default="Dental Office",
        min_length=FieldLimits.OFFICE_NAME_MIN,
        max_length=FieldLimits.OFFICE_NAME_MAX,
        description="Name of the dental office",
        examples=["Smile Dental", "Family Dentistry"],
    )
    system_prompt: str = Field(
        min_length=FieldLimits.SYSTEM_PROMPT_MIN,
        max_length=FieldLimits.SYSTEM_PROMPT_MAX,
        description="Agent behavior instructions. Keep concise (~2 paragraphs max) to control token usage.",
        examples=["You are a helpful dental office assistant. Be friendly and professional."],
    )
    first_message: str = Field(
        min_length=FieldLimits.FIRST_MESSAGE_MIN,
        max_length=FieldLimits.FIRST_MESSAGE_MAX,
        description="Initial greeting message to patients",
        examples=["Hello! Thank you for calling. How can I help you today?"],
    )
    voice_id: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.VOICE_ID_MAX,
        description="Voice ID for text-to-speech (optional)",
        examples=["alloy", "echo", "onyx"],
    )
    location_id: UUID = Field(
        description="Location ID for this agent",
    )

    @field_validator('agent_name', 'office_name', mode='before')
    @classmethod
    def validate_name_fields(cls, v: str) -> str:
        """Sanitize and validate name fields."""
        if v is None:
            return ""
        v = sanitize_string(v)
        v = validate_no_html(v, "Name")
        return v

    @field_validator('system_prompt', mode='before')
    @classmethod
    def validate_system_prompt(cls, v: str) -> str:
        """Validate system_prompt - sanitize and check length for token control."""
        if v is None:
            raise ValueError('system_prompt is required')
        
        v = sanitize_string(v)
        
        if len(v) == 0:
            raise ValueError('system_prompt cannot be empty')
        
        v = validate_length(
            v,
            FieldLimits.SYSTEM_PROMPT_MIN,
            FieldLimits.SYSTEM_PROMPT_MAX,
            "system_prompt"
        )
        
        # No HTML allowed
        v = validate_no_html(v, "system_prompt")
        
        return v

    @field_validator('first_message', mode='before')
    @classmethod
    def validate_first_message(cls, v: str) -> str:
        """Validate first_message - sanitize and check length."""
        if v is None:
            raise ValueError('first_message is required')
        
        v = sanitize_string(v)
        
        if len(v) == 0:
            raise ValueError('first_message cannot be empty')
        
        v = validate_length(
            v,
            FieldLimits.FIRST_MESSAGE_MIN,
            FieldLimits.FIRST_MESSAGE_MAX,
            "first_message"
        )
        
        return v

    @field_validator('voice_id', mode='before')
    @classmethod
    def validate_voice_id(cls, v: Optional[str]) -> Optional[str]:
        """Validate voice_id if provided."""
        if v is None or v == "":
            return None
        v = sanitize_string(v)
        if len(v) > FieldLimits.VOICE_ID_MAX:
            raise ValueError(f'voice_id must be no more than {FieldLimits.VOICE_ID_MAX} characters')
        return v


class AgentCreate(AgentBase):
    """Schema for creating an agent. Inherits all validation from AgentBase."""
    pass


class AgentUpdate(BaseModel):
    """
    Schema for updating an agent.
    
    All fields are optional. Same validation rules as AgentBase apply
    to any provided values.
    """
    model_config = ConfigDict(str_strip_whitespace=True)

    agent_name: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.AGENT_NAME_MIN,
        max_length=FieldLimits.AGENT_NAME_MAX,
    )
    office_name: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.OFFICE_NAME_MIN,
        max_length=FieldLimits.OFFICE_NAME_MAX,
    )
    system_prompt: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.SYSTEM_PROMPT_MIN,
        max_length=FieldLimits.SYSTEM_PROMPT_MAX,
    )
    first_message: Optional[str] = Field(
        default=None,
        min_length=FieldLimits.FIRST_MESSAGE_MIN,
        max_length=FieldLimits.FIRST_MESSAGE_MAX,
    )
    voice_id: Optional[str] = Field(
        default=None,
        max_length=FieldLimits.VOICE_ID_MAX,
    )
    location_id: Optional[UUID] = Field(
        default=None,
        description="Location ID for this agent",
    )

    @field_validator('agent_name', 'office_name', mode='before')
    @classmethod
    def validate_name_fields(cls, v: Optional[str]) -> Optional[str]:
        """Sanitize and validate name fields if provided."""
        if v is None:
            return None
        v = sanitize_string(v)
        if not v:
            return None
        v = validate_no_html(v, "Name")
        return v

    @field_validator('system_prompt', mode='before')
    @classmethod
    def validate_system_prompt(cls, v: Optional[str]) -> Optional[str]:
        """Validate system_prompt if provided."""
        if v is None:
            return None
        
        v = sanitize_string(v)
        if not v:
            raise ValueError('system_prompt cannot be empty when provided')
        
        v = validate_length(
            v,
            FieldLimits.SYSTEM_PROMPT_MIN,
            FieldLimits.SYSTEM_PROMPT_MAX,
            "system_prompt"
        )
        v = validate_no_html(v, "system_prompt")
        return v

    @field_validator('first_message', mode='before')
    @classmethod
    def validate_first_message(cls, v: Optional[str]) -> Optional[str]:
        """Validate first_message if provided."""
        if v is None:
            return None
        
        v = sanitize_string(v)
        if not v:
            raise ValueError('first_message cannot be empty when provided')
        
        v = validate_length(
            v,
            FieldLimits.FIRST_MESSAGE_MIN,
            FieldLimits.FIRST_MESSAGE_MAX,
            "first_message"
        )
        return v

    @field_validator('voice_id', mode='before')
    @classmethod
    def validate_voice_id(cls, v: Optional[str]) -> Optional[str]:
        """Validate voice_id if provided."""
        if v is None or v == "":
            return None
        v = sanitize_string(v)
        if len(v) > FieldLimits.VOICE_ID_MAX:
            raise ValueError(f'voice_id must be no more than {FieldLimits.VOICE_ID_MAX} characters')
        return v


class Agent(BaseModel):
    """
    Agent response schema.
    
    Note: This does NOT inherit from AgentBase to avoid applying input validation
    to data returned from the database. Existing data may exceed the new limits.
    """
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    agent_id: str
    organization_id: UUID
    agent_name: str = "Assistant"
    office_name: str = "Dental Office"
    system_prompt: str
    first_message: str
    voice_id: Optional[str] = None
    location_id: UUID
    created_at: datetime
