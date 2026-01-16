"""Voice schemas."""
from pydantic import BaseModel, ConfigDict
from datetime import datetime
from typing import Optional, Dict, Any
from uuid import UUID


class VoiceResponse(BaseModel):
    """Voice response schema for listing available voices."""
    model_config = ConfigDict(from_attributes=True)

    voice_id: UUID
    external_id: str
    source: str  # 'cartesia' or 'elevenlabs'
    name: str
    description: Optional[str] = None
    preview_url: Optional[str] = None
    language: Optional[str] = None
    gender: Optional[str] = None
    labels: Dict[str, Any] = {}
    is_active: bool = True
    created_at: datetime
    updated_at: datetime



