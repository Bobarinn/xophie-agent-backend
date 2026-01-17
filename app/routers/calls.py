"""Call routes with caching and real-time updates."""
import re
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Header
from uuid import UUID
from datetime import datetime, timezone
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.location_access import build_location_filters, ensure_location_access
from app.auth.api_key import verify_agent_api_key
from app.schemas.call import Call, CallCreate, CallUpdate, CallTranscript, CallEvent, CallCreateFromAgentRequest, FullTranscriptRequest
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit, audit_logger
from app.utils.pagination import PaginationParams, PaginatedResponse
from app.utils.cache import invalidate_calls_cache, invalidate_analytics_cache
from app.utils.idempotency import (
    check_idempotency_key,
    store_idempotency_key,
)
import json

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/calls", tags=["calls"])


@router.get("", response_model=PaginatedResponse[Call])
async def list_calls(
    status_filter: str | None = None,
    phone_search: str | None = None,
    location_id: str | None = None,
    pagination: PaginationParams = Depends(),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("call:read")),
):
    """
    List calls for the current organization with optional filtering.
    
    **Filter Options:**
    - `status_filter`: Filter by call status (in_progress, completed, failed, missed)
    - `phone_search`: Search by phone number (matches from_phone or to_phone, case-insensitive substring)
    
    **Pagination:**
    - `page`: Page number (default: 1)
    - `page_size`: Items per page (default: 20, max: 100)
    
    **Examples:**
    - `GET /calls?phone_search=555-1234` — find calls with this phone number
    - `GET /calls?status_filter=completed&phone_search=+1254` — completed calls matching phone
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(user, client, location_id)
        filters = {"organization_id": user.organization_id, **location_filters}
        if status_filter:
            filters["status"] = status_filter

        calls = await client.select(
            "calls",
            filters=filters,
            order="started_at.desc",
        )
        
        # Apply phone search filter in Python (substring match on from_phone or to_phone)
        # Use `or ""` to handle None values (not just missing keys)
        if phone_search:
            search_lower = phone_search.lower()
            calls = [
                c for c in calls
                if search_lower in (c.get("from_phone") or "").lower()
                or search_lower in (c.get("to_phone") or "").lower()
            ]
        
        # Get total count after filtering
        total = len(calls)
        
        # Apply pagination manually after filtering
        start_idx = pagination.offset
        end_idx = start_idx + pagination.limit
        paginated_calls = calls[start_idx:end_idx]

    return PaginatedResponse.create(
        [Call(**call) for call in paginated_calls], total, pagination.page, pagination.page_size
    )


@router.get("/{call_id}", response_model=Call)
async def get_call(
    call_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("call:read")),
):
    """Get a specific call."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        calls = await client.select(
            "calls",
            filters={"call_id": str(call_id), "organization_id": user.organization_id},
        )

    if not calls:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Call not found"
        )

    async with get_user_scoped_client(user.access_token) as client:
        call_location_id = calls[0].get("location_id")
        if call_location_id:
            await ensure_location_access(user, client, str(call_location_id))

    return Call(**calls[0])


@router.post("/agent", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_agent_api_key)])
async def create_call_from_agent(
    data: CallCreateFromAgentRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    x_call_id: Optional[str] = Header(None, alias="X-Call-ID"),
):
    """
    Create a call record from the LiveKit agent.
    
    This endpoint is called when room metadata is updated by the agent.
    Phone numbers are extracted from the room name pattern.
    
    **Authentication:** Requires X-API-Key header with valid agent API key.
    
    **Headers:**
    - `X-API-Key`: Required. Agent API key.
    - `Idempotency-Key`: Optional. Prevents duplicate call creation.
    - `X-Call-ID`: Optional. For tracing/logging purposes.
    
    **Idempotency:**
    - If `Idempotency-Key` header is provided, checks cache first.
    - If key exists, returns the cached response (no duplicate created).
    - If not provided, uses room_name for built-in idempotency.
    
    **Response:**
    - `status`: "success" for new calls, "exists" for duplicates
    - `call_id`: UUID of the call record
    - `room_name`: LiveKit room name
    """
    room_name = data.room_name
    
    # Check idempotency key first (if provided)
    if idempotency_key:
        exists, cached_response = await check_idempotency_key(idempotency_key, namespace="calls")
        if exists and cached_response:
            logger.info(f"Idempotency hit for call creation: {idempotency_key}")
            return cached_response
    
    # Extract phone numbers from room name pattern: CALL_<from_phone>_<random>
    # Pattern: CALL_+12544474042_rzoL3FaXMdUw
    phone_pattern = r'CALL_([\+0-9]+)_'
    match = re.search(phone_pattern, room_name)
    
    if not match:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not extract phone number from room name: {room_name}"
        )
    
    from_phone = match.group(1)
    # Use called_number if provided, otherwise fall back to to_phone, otherwise "unknown"
    to_phone = data.called_number or data.to_phone or "unknown"
    
    async with get_admin_scoped_client() as client:
        # Verify agent exists and belongs to organization
        agents = await client.select(
            "agents",
            filters={"agent_id": data.agent_id, "organization_id": data.organization_id},
            limit=1,
        )
        
        if not agents:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent '{data.agent_id}' not found for organization"
            )
        
        # Check if call already exists (built-in idempotency by room_name)
        existing_calls = await client.select(
            "calls",
            filters={"livekit_room_name": room_name},
            limit=1,
        )
        
        if existing_calls:
            call_id = existing_calls[0]["call_id"]
            response = {"status": "exists", "call_id": str(call_id), "room_name": room_name}
            
            audit_logger.info(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "call_create_from_agent_duplicate",
                    "call_id": str(call_id),
                    "room_name": room_name,
                    "agent_id": data.agent_id,
                    "to_phone": to_phone,
                    "x_call_id": x_call_id,
                })
            )
            
            # Store in idempotency cache if key was provided
            if idempotency_key:
                await store_idempotency_key(idempotency_key, response, namespace="calls")
            
            return response
        
        # Parse call_started_at
        try:
            started_at_str = data.call_started_at.replace('Z', '+00:00')
            started_at = datetime.fromisoformat(started_at_str)
            # Convert to UTC and remove timezone (store as UTC naive)
            if started_at.tzinfo:
                started_at = started_at.astimezone(timezone.utc).replace(tzinfo=None)
            # If no timezone, assume UTC
        except Exception as e:
            print(f"⚠️  Failed to parse call_started_at '{data.call_started_at}', using current time: {e}")
            started_at = datetime.utcnow()
        
        agent_location_id = agents[0].get("location_id") if agents else None
        if data.location_id and agent_location_id and str(agent_location_id) != str(data.location_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="location_id does not match agent's assigned location",
            )
        location_id = data.location_id or (str(agent_location_id) if agent_location_id else None)
        if not location_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="location_id is required for call creation",
            )

        # Create call record
        call_data = {
            "organization_id": data.organization_id,
            "agent_id": data.agent_id,
            "livekit_room_name": room_name,
            "from_phone": from_phone,
            "to_phone": to_phone,
            "status": "in_progress",
            "started_at": started_at.isoformat(),
            "location_id": location_id,
        }
        
        # Add optional fields if provided
        if data.sip_call_id:
            call_data["sip_call_id"] = data.sip_call_id
        
        calls = await client.insert("calls", call_data)
        
        if not calls:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create call record"
            )
        
        call_id = calls[0]["call_id"]
        
        # Create call event
        await client.insert(
            "call_events",
            {
                "call_id": str(call_id),
                "organization_id": data.organization_id,
                "event_type": "call_started",
                "payload": {
                    "room_name": room_name,
                    "agent_id": data.agent_id,
                    "source": "agent_metadata_update",
                    "x_call_id": x_call_id,
                    "location_id": location_id,
                },
            },
        )
        
        audit_logger.info(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "call_created_from_agent",
                "call_id": str(call_id),
                "organization_id": data.organization_id,
                "room_name": room_name,
                "agent_id": data.agent_id,
                "from_phone": from_phone,
                "to_phone": to_phone,
                "location_id": location_id,
                "x_call_id": x_call_id,
            })
        )
        
        # Invalidate caches (calls + analytics since count changed)
        await invalidate_calls_cache(data.organization_id)
        await invalidate_analytics_cache(data.organization_id)
        
        print(f"✅ Created call record from agent: call_id={call_id}, room={room_name}, agent={data.agent_id}")
        
        response = {
            "status": "success",
            "call_id": str(call_id),
            "room_name": room_name,
        }
        
        # Store in idempotency cache if key was provided
        if idempotency_key:
            await store_idempotency_key(idempotency_key, response, namespace="calls")
        
        return response


@router.post("/agent/transcript/rough", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_agent_api_key)])
async def save_rough_transcript(
    data: FullTranscriptRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    x_call_id: Optional[str] = Header(None, alias="X-Call-ID"),
):
    """
    Save rough transcript from the LiveKit agent.
    
    This endpoint saves the complete conversation transcript as a "rough" transcript
    captured during the call. Rough transcripts are real-time transcripts captured
    during the call. Final transcripts are processed separately via Deepgram batch
    transcription after the call ends.
    
    **Authentication:** Requires X-API-Key header with valid agent API key.
    
    **Headers:**
    - `X-API-Key`: Required. Agent API key.
    - `Idempotency-Key`: Optional. Prevents duplicate transcript saves.
    - `X-Call-ID`: Optional. For tracing/logging purposes.
    
    **Idempotency:**
    - If `Idempotency-Key` is provided, returns cached response for duplicates.
    - Built-in idempotency: updates existing transcript if one already exists.
    """
    room_name = data.room_name
    
    # Check idempotency key first (if provided)
    if idempotency_key:
        exists, cached_response = await check_idempotency_key(idempotency_key, namespace="transcripts")
        if exists and cached_response:
            logger.info(f"Idempotency hit for transcript save: {idempotency_key}")
            return cached_response
    
    async with get_admin_scoped_client() as client:
        # Find the call by room_name
        calls = await client.select(
            "calls",
            filters={"livekit_room_name": room_name},
            order="started_at.desc",
            limit=1,
        )
        
        if not calls:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Call not found for room '{room_name}'"
            )
        
        call = calls[0]
        call_id = str(call["call_id"])
        organization_id = str(call["organization_id"])
        
        # Verify agent and organization match
        if call["agent_id"] != data.agent_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Agent ID mismatch: call belongs to '{call['agent_id']}', but request specifies '{data.agent_id}'"
            )
        
        if str(call["organization_id"]) != data.organization_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization ID mismatch"
            )
        
        # Check if rough transcript already exists
        if call.get("rough_transcript_id"):
            print(f"⚠️  Rough transcript already exists for call {call_id}, updating...")
        
        # Structure the content JSONB - include transcripts array and metadata
        transcript_content = {
            "transcripts": [item.model_dump() for item in data.transcripts],
            "call_ended_at": data.call_ended_at,
            "total_turns": data.total_turns,
            "room_name": room_name,
            "agent_id": data.agent_id,
        }
        
        # Create or update transcript record
        transcript_id = None
        
        if call.get("rough_transcript_id"):
            # Check if transcript record exists
            existing_transcripts = await client.select(
                "call_transcripts",
                filters={"transcript_id": call["rough_transcript_id"]},
                limit=1,
            )
            
            if existing_transcripts:
                # Update existing transcript content
                await client.update(
                    "call_transcripts",
                    {"transcript_id": call["rough_transcript_id"]},
                    {"content": transcript_content},
                )
                transcript_id = call["rough_transcript_id"]
            else:
                # Transcript ID exists in call but record doesn't (orphaned) - create new one
                transcripts = await client.insert(
                    "call_transcripts",
                    {
                        "call_id": call_id,
                        "organization_id": organization_id,
                        "transcript_type": "rough",
                        "provider": "livekit-realtime",
                        "content": transcript_content,
                        "confidence": None,  # Realtime transcripts typically don't have confidence scores
                    },
                )
                if not transcripts:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Failed to create transcript record"
                    )
                transcript_id = transcripts[0]["transcript_id"]
        else:
            # Create new transcript (common case - rough transcript doesn't exist yet)
            transcripts = await client.insert(
                "call_transcripts",
                {
                    "call_id": call_id,
                    "organization_id": organization_id,
                    "transcript_type": "rough",
                    "provider": "livekit-realtime",
                    "content": transcript_content,
                    "confidence": None,  # Realtime transcripts typically don't have confidence scores
                },
            )
            
            if not transcripts:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to create transcript record"
                )
            
            transcript_id = transcripts[0]["transcript_id"]
        
        # Always update call with rough_transcript_id to ensure it's linked
        # Query call by room_name and organization_id for safety
        await client.update(
            "calls",
            {"call_id": call_id, "organization_id": organization_id},
            {"rough_transcript_id": str(transcript_id)},
        )
        
        # Create call event
        await client.insert(
            "call_events",
            {
                "call_id": call_id,
                "organization_id": organization_id,
                "event_type": "rough_transcript_saved",
                "payload": {
                    "transcript_id": str(transcript_id),
                    "total_turns": data.total_turns,
                    "call_ended_at": data.call_ended_at,
                },
            },
        )
        
        audit_logger.info(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "rough_transcript_saved_from_agent",
                "call_id": call_id,
                "transcript_id": str(transcript_id),
                "organization_id": organization_id,
                "room_name": room_name,
                "total_turns": data.total_turns,
            })
        )
        
        print(f"✅ Saved rough transcript: transcript_id={transcript_id}, call_id={call_id}, turns={data.total_turns}")
        
        response = {
            "status": "success",
            "transcript_id": str(transcript_id),
            "call_id": call_id,
            "total_turns": data.total_turns,
        }
        
        # Store in idempotency cache if key was provided
        if idempotency_key:
            await store_idempotency_key(idempotency_key, response, namespace="transcripts")
        
        return response


@router.post("", response_model=Call, status_code=status.HTTP_201_CREATED)
async def create_call(
    data: CallCreate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("call:write")),
):
    """Create a new call record."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        calls = await client.insert(
            "calls",
            {
                "organization_id": user.organization_id,
                **data.model_dump(),
                "status": "in_progress",
                "started_at": datetime.utcnow().isoformat(),
            },
        )

    if not calls:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create call",
        )

    call_id = calls[0]["call_id"]
    log_audit(user, "/calls", "create", "call", str(call_id))

    # Invalidate caches
    org_id = str(user.organization_id)
    await invalidate_calls_cache(org_id)
    await invalidate_analytics_cache(org_id)

    return Call(**calls[0])


@router.patch("/{call_id}", response_model=Call)
async def update_call(
    call_id: UUID,
    data: CallUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("call:write")),
):
    """Update a call."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    update_data = data.model_dump(exclude_unset=True)
    
    # Convert datetime to ISO format if present
    if "ended_at" in update_data and update_data["ended_at"]:
        if isinstance(update_data["ended_at"], datetime):
            update_data["ended_at"] = update_data["ended_at"].isoformat()

    async with get_user_scoped_client(user.access_token) as client:
        calls = await client.update(
            "calls",
            {"call_id": str(call_id), "organization_id": user.organization_id},
            update_data,
        )

    if not calls:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Call not found"
        )

    log_audit(
        user,
        f"/calls/{call_id}",
        "update",
        "call",
        str(call_id),
        {"updated_fields": list(update_data.keys())},
    )

    # Invalidate caches
    org_id = str(user.organization_id)
    await invalidate_calls_cache(org_id, str(call_id))
    await invalidate_analytics_cache(org_id)

    return Call(**calls[0])


@router.get("/{call_id}/transcripts", response_model=list[CallTranscript])
async def list_call_transcripts(
    call_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("call:read")),
):
    """List transcripts for a specific call."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    # Verify call belongs to organization
    async with get_user_scoped_client(user.access_token) as client:
        calls = await client.select(
            "calls",
            filters={"call_id": str(call_id), "organization_id": user.organization_id},
        )

        if not calls:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Call not found"
            )

        transcripts = await client.select(
            "call_transcripts",
            filters={"call_id": str(call_id)},
            order="created_at.desc",
        )

    return [CallTranscript(**t) for t in transcripts]


@router.get("/{call_id}/events", response_model=list[CallEvent])
async def list_call_events(
    call_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("call:read")),
):
    """List events for a specific call."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    # Verify call belongs to organization
    async with get_user_scoped_client(user.access_token) as client:
        calls = await client.select(
            "calls",
            filters={"call_id": str(call_id), "organization_id": user.organization_id},
        )

        if not calls:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Call not found"
            )

        events = await client.select(
            "call_events",
            filters={"call_id": str(call_id)},
            order="created_at.asc",
        )

    return [CallEvent(**e) for e in events]

