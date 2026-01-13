"""Voice routes for listing available TTS voices."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Optional, List
from uuid import UUID

from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.schemas.voice import VoiceResponse
from app.supabase.client import get_user_scoped_client
from app.utils.cache import cached

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voices", tags=["voices"])

# Cache TTL: 10 minutes (voices don't change often)
VOICES_CACHE_TTL_SECONDS = 600


@router.get("", response_model=List[VoiceResponse])
@cached(ttl_seconds=VOICES_CACHE_TTL_SECONDS)
async def list_voices(
    source: Optional[str] = Query(None, description="Filter by source: 'cartesia' or 'elevenlabs'"),
    language: Optional[str] = Query(None, description="Filter by language code (e.g., 'en', 'es')"),
    gender: Optional[str] = Query(None, description="Filter by gender (e.g., 'masculine', 'feminine')"),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("agent:read")),  # Same permission as viewing agents
):
    """
    List all available voices for TTS.
    
    Returns voices from both Cartesia and ElevenLabs that can be used
    when creating or updating agents.
    
    Filters:
    - source: Filter by provider ('cartesia' or 'elevenlabs')
    - language: Filter by language code ('en', 'es', 'fr', etc.)
    - gender: Filter by gender presentation
    """
    async with get_user_scoped_client(user.access_token) as client:
        # Build filters
        filters = {"is_active": True}
        
        if source:
            if source not in ("cartesia", "elevenlabs"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="source must be 'cartesia' or 'elevenlabs'"
                )
            filters["source"] = source
        
        if language:
            filters["language"] = language
        
        if gender:
            filters["gender"] = gender
        
        voices = await client.select(
            "voices",
            filters=filters,
            order="name.asc",
        )
    
    return [VoiceResponse(**voice) for voice in voices]


@router.get("/{voice_id}", response_model=VoiceResponse)
@cached(ttl_seconds=VOICES_CACHE_TTL_SECONDS)
async def get_voice(
    voice_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("agent:read")),
):
    """
    Get details for a specific voice.
    
    Use this to get the preview_url to let users listen to the voice
    before selecting it.
    """
    async with get_user_scoped_client(user.access_token) as client:
        voices = await client.select(
            "voices",
            filters={"voice_id": str(voice_id), "is_active": True},
        )
    
    if not voices:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Voice not found"
        )
    
    return VoiceResponse(**voices[0])


@router.get("/by-external-id/{external_id}", response_model=VoiceResponse)
@cached(ttl_seconds=VOICES_CACHE_TTL_SECONDS)
async def get_voice_by_external_id(
    external_id: str,
    source: Optional[str] = Query(None, description="Source to disambiguate if same ID exists in both"),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("agent:read")),
):
    """
    Get voice details by the external provider ID.
    
    Useful when you have the Cartesia or ElevenLabs voice ID and need
    to look up the full details.
    """
    async with get_user_scoped_client(user.access_token) as client:
        filters = {"external_id": external_id, "is_active": True}
        
        if source:
            if source not in ("cartesia", "elevenlabs"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="source must be 'cartesia' or 'elevenlabs'"
                )
            filters["source"] = source
        
        voices = await client.select(
            "voices",
            filters=filters,
        )
    
    if not voices:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Voice not found"
        )
    
    # If multiple voices found (same external_id in different sources), return first
    return VoiceResponse(**voices[0])

