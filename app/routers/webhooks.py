"""Webhook routes for LiveKit and Deepgram callbacks."""
import asyncio
from fastapi import APIRouter, Request, HTTPException, Depends, status
from typing import Dict, Any, Optional
from uuid import UUID
from pydantic import BaseModel, Field
from app.config import settings
from app.supabase.client import get_admin_scoped_client
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.utils.deepgram import submit_audio_for_transcription
from app.utils.logging import audit_logger
from app.utils.s3 import convert_s3_to_url
from app.utils.summary import generate_call_summary, get_cached_summary
from datetime import datetime
import json

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


# =============================================================================
# SUMMARY GENERATION SCHEMAS
# =============================================================================

class GenerateSummaryRequest(BaseModel):
    """Request schema for manual summary generation."""
    call_id: UUID = Field(..., description="The call ID to generate summary for")


class SummaryResponse(BaseModel):
    """Response schema for summary generation."""
    success: bool
    message: str
    call_id: str
    summary: Optional[str] = None
    transcript_type: Optional[str] = None
    generated_at: Optional[str] = None


async def handle_room_started(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle room_started event - just log, call creation is handled by agent endpoint.
    
    NOTE: Calls are now created by the agent calling /calls/create-from-agent
    when room metadata is updated. This handler just logs the event and verifies
    the call record exists.
    
    Expected event structure:
    {
        "event": "room_started",
        "room": {
            "name": "room-name",
            ...
        }
    }
    """
    room = event.get("room", {})
    room_name = room.get("name")
    
    if not room_name:
        print("❌ room_started: Missing room name")
        return {"status": "error", "message": "Missing room name"}
    
    async with get_admin_scoped_client() as client:
        # Check if call exists (should exist if agent called the endpoint)
        calls = await client.select(
            "calls",
            filters={"livekit_room_name": room_name},
            limit=1,
        )
        
        if calls:
            call_id = calls[0]["call_id"]
            print(f"✅ room_started: Call already exists for room '{room_name}' (call_id: {call_id})")
            audit_logger.info(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "room_started_webhook_received",
                    "room_name": room_name,
                    "call_id": str(call_id),
                    "call_exists": True,
                })
            )
        else:
            print(f"⚠️ room_started: No call record found for room '{room_name}' - agent may not have called create endpoint yet")
            audit_logger.info(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "room_started_webhook_received",
                    "room_name": room_name,
                    "call_exists": False,
                    "message": "Call record not found - agent may not have created it yet",
                })
            )
    
    return {"status": "success", "message": "Room started event logged"}


async def handle_room_finished(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle room_finished event - update call status to completed.
    
    Expected event structure:
    {
        "event": "room_finished",
        "room": {
            "name": "room-name",
            ...
        }
    }
    """
    room = event.get("room", {})
    room_name = room.get("name")
    
    if not room_name:
        print("❌ room_finished: Missing room name")
        return {"status": "error", "message": "Missing room name"}
    
    # LOG METADATA AVAILABILITY
    metadata_str = room.get("metadata")
    has_metadata = metadata_str is not None and metadata_str != ""
    try:
        metadata = json.loads(metadata_str) if isinstance(metadata_str, str) else (metadata_str or {})
        metadata_keys = list(metadata.keys()) if metadata else []
        agent_id_in_metadata = metadata.get("agent_id")
        print(f"📋 room_finished: Room '{room_name}' - metadata present: {has_metadata}, keys: {metadata_keys}, agent_id: {agent_id_in_metadata}")
    except (json.JSONDecodeError, TypeError):
        print(f"📋 room_finished: Room '{room_name}' - metadata present: {has_metadata}, parse failed")
    
    async with get_admin_scoped_client() as client:
        # Find call by room_name
        calls = await client.select(
            "calls",
            filters={"livekit_room_name": room_name},
            order="started_at.desc",
            limit=1,
        )
        
        if not calls:
            print(f"❌ room_finished: No call found for room '{room_name}'")
            return {"status": "error", "message": "Call not found"}
        
        call = calls[0]
        call_id = call["call_id"]
        organization_id = call["organization_id"]
        
        # Calculate duration if started_at is available
        duration_seconds = None
        if call.get("started_at"):
            try:
                started = datetime.fromisoformat(call["started_at"].replace("Z", "+00:00"))
                ended = datetime.utcnow()
                duration_seconds = int((ended - started.replace(tzinfo=None)).total_seconds())
            except Exception as e:
                print(f"⚠️ room_finished: Error calculating duration: {e}")
        
        # Update call status
        await client.update(
            "calls",
            {"call_id": str(call_id)},
            {
                "status": "completed",
                "ended_at": datetime.utcnow().isoformat(),
                "duration_seconds": duration_seconds,
            },
        )
        
        # Create call event
        await client.insert(
            "call_events",
            {
                "call_id": str(call_id),
                "organization_id": str(organization_id),
                "event_type": "call_ended",
                "payload": {
                    "room_name": room_name,
                    "duration_seconds": duration_seconds,
                },
            },
        )
        
        audit_logger.info(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "call_completed",
                "call_id": str(call_id),
                "organization_id": str(organization_id),
                "duration_seconds": duration_seconds,
            })
        )
        
        return {"status": "success", "call_id": str(call_id)}


async def handle_egress_started(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle egress_started event - track when recording starts."""
    egress_info = event.get("egressInfo", {})
    room_name = egress_info.get("roomName")
    egress_id = egress_info.get("egressId")
    
    if not room_name:
        return {"status": "ignored", "message": "Missing room name"}
    
    async with get_admin_scoped_client() as client:
        calls = await client.select(
            "calls",
            filters={"livekit_room_name": room_name},
            order="started_at.desc",
            limit=1,
        )
        
        if not calls:
            print(f"⚠️ egress_started: Call not found for room '{room_name}' (egress_id: {egress_id})")
            return {"status": "ignored", "message": "Call not found"}
        
        call = calls[0]
        
        await client.insert(
            "call_events",
            {
                "call_id": str(call["call_id"]),
                "organization_id": str(call["organization_id"]),
                "event_type": "egress_started",
                "payload": {
                    "egress_id": egress_info.get("egressId"),
                },
            },
        )
    
    return {"status": "success"}


async def handle_egress_updated(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle egress_updated event - track recording progress."""
    egress_info = event.get("egressInfo", {})
    room_name = egress_info.get("roomName")
    
    if not room_name:
        return {"status": "ignored", "message": "Missing room name"}
    
    async with get_admin_scoped_client() as client:
        calls = await client.select(
            "calls",
            filters={"livekit_room_name": room_name},
            order="started_at.desc",
            limit=1,
        )
        
        if not calls:
            # Only log if status indicates an issue (not just progress updates)
            status = egress_info.get("status", "")
            if status in ["EGRESS_ENDING", "EGRESS_COMPLETE", "EGRESS_FAILED"]:
                print(f"⚠️ egress_updated: Call not found for room '{room_name}' (status: {status})")
            return {"status": "ignored", "message": "Call not found"}
        
        call = calls[0]
        
        await client.insert(
            "call_events",
            {
                "call_id": str(call["call_id"]),
                "organization_id": str(call["organization_id"]),
                "event_type": "egress_updated",
                "payload": {
                    "egress_id": egress_info.get("egressId"),
                    "status": egress_info.get("status"),
                },
            },
        )
    
    return {"status": "success"}


async def handle_egress_ended(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle egress_ended event - update call with audio URL and submit to Deepgram.
    
    Expected event structure:
    {
        "event": "egress_ended",
        "egressInfo": {
            "egressId": "...",
            "roomName": "...",
            "file": {
                "filename": "...",
                "location": "s3://bucket/path/file.mp4"
            },
            ...
        }
    }
    """
    egress_info = event.get("egressInfo", {})
    room_name = egress_info.get("roomName")
    egress_id = egress_info.get("egressId")
    
    if not room_name:
        print("❌ egress_ended: Missing room name")
        return {"status": "error", "message": "Missing room name"}
    
    # Extract file location/URL
    file_info = egress_info.get("file") or egress_info.get("filepath") or {}
    file_location = file_info.get("location") or file_info.get("filename") or egress_info.get("file")
    
    if not file_location:
        print(f"❌ egress_ended: Missing file location for room '{room_name}' (egress_id: {egress_id})")
        return {"status": "error", "message": "Missing file location"}
    
    async with get_admin_scoped_client() as client:
        calls = await client.select(
            "calls",
            filters={"livekit_room_name": room_name},
            order="started_at.desc",
            limit=1,
        )
        
        if not calls:
            print(f"❌ egress_ended: Call not found for room '{room_name}' (egress_id: {egress_id}) - audio file location: {file_location}")
            return {"status": "error", "message": "Call not found"}
        
        call = calls[0]
        call_id = call["call_id"]
        organization_id = call["organization_id"]
        
        # Convert S3 location to presigned URL for Deepgram
        # Presigned URLs provide temporary access to private S3 objects
        print(f"🔗 Generating presigned URL for file_location: {file_location}")
        audio_url = convert_s3_to_url(file_location, use_presigned=True)
        print(f"✅ Presigned URL generated: {audio_url[:100]}..." if len(audio_url) > 100 else f"✅ Presigned URL generated: {audio_url}")
        
        # Update call with audio recording URL (store the permanent S3 location)
        # Presigned URLs expire, so we store the permanent S3 location or public URL
        permanent_url = file_location if file_location.startswith("s3://") else audio_url
        await client.update(
            "calls",
            {"call_id": str(call_id)},
            {"audio_recording_url": permanent_url},
        )
        
        # Create call event
        await client.insert(
            "call_events",
            {
                "call_id": str(call_id),
                "organization_id": str(organization_id),
                "event_type": "egress_completed",
                "payload": {
                    "egress_id": egress_info.get("egressId"),
                    "file_location": file_location,
                    "audio_url": audio_url,
                },
            },
        )
        
        # Submit audio to Deepgram for final transcription (async)
        if settings.webhook_base_url:
            # Deepgram may have issues with callback URLs that contain query parameters
            # Instead, we'll pass call_id in the URL path and extract it in the webhook handler
            # Format: /webhooks/deepgram/transcript/{call_id}
            deepgram_callback_url = f"{settings.webhook_base_url.rstrip('/')}/webhooks/deepgram/transcript/{call_id}"
            
            print(f"🚀 Submitting audio to Deepgram for call {call_id}")
            print(f"   Audio URL: {audio_url[:100]}..." if len(audio_url) > 100 else f"   Audio URL: {audio_url}")
            print(f"   Callback URL: {deepgram_callback_url}")
            
            try:
                response = await submit_audio_for_transcription(
                    audio_url=audio_url,
                    callback_url=deepgram_callback_url,
                    call_id=str(call_id),
                    model="nova-3-medical",
                )
                
                request_id = response.get("request_id")
                print(f"✅ Deepgram submission successful - Request ID: {request_id}")
                
                if request_id:
                    await client.insert(
                        "call_events",
                        {
                            "call_id": str(call_id),
                            "organization_id": str(organization_id),
                            "event_type": "deepgram_submitted",
                            "payload": {"request_id": request_id, "audio_url": audio_url},
                        },
                    )
            except Exception as e:
                print(f"❌ Deepgram submission failed: {str(e)}")
                await client.insert(
                    "call_events",
                    {
                        "call_id": str(call_id),
                        "organization_id": str(organization_id),
                        "event_type": "deepgram_submission_failed",
                        "payload": {"error": str(e), "audio_url": audio_url},
                    },
                )
        else:
            print("⚠️  WEBHOOK_BASE_URL not set, skipping Deepgram submission")
        
        audit_logger.info(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "egress_completed",
                "call_id": str(call_id),
                "organization_id": str(organization_id),
                "audio_url": audio_url,
            })
        )
    
    return {"status": "success"}


async def handle_participant_joined(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle participant_joined event - track participant joining."""
    room = event.get("room", {})
    participant = event.get("participant", {})
    room_name = room.get("name")
    participant_identity = participant.get("identity", "unknown")
    participant_kind = participant.get("kind", "unknown")
    
    if not room_name:
        return {"status": "ignored", "message": "Missing room name"}
    
    # LOG METADATA AVAILABILITY - metadata might be set by now
    metadata_str = room.get("metadata")
    has_metadata = metadata_str is not None and metadata_str != ""
    try:
        metadata = json.loads(metadata_str) if isinstance(metadata_str, str) else (metadata_str or {})
        metadata_keys = list(metadata.keys()) if metadata else []
        agent_id_in_metadata = metadata.get("agent_id")
        print(f"📋 participant_joined: Room '{room_name}', participant '{participant_identity}' ({participant_kind}) - metadata present: {has_metadata}, keys: {metadata_keys}, agent_id: {agent_id_in_metadata}")
    except (json.JSONDecodeError, TypeError):
        print(f"📋 participant_joined: Room '{room_name}', participant '{participant_identity}' ({participant_kind}) - metadata present: {has_metadata}, parse failed")
    
    async with get_admin_scoped_client() as client:
        calls = await client.select(
            "calls",
            filters={"livekit_room_name": room_name},
            order="started_at.desc",
            limit=1,
        )
        
        if not calls:
            # Silently ignore - call may not exist if room_started failed
            return {"status": "ignored", "message": "Call not found"}
        
        call = calls[0]
        
        await client.insert(
            "call_events",
            {
                "call_id": str(call["call_id"]),
                "organization_id": str(call["organization_id"]),
                "event_type": "participant_joined",
                "payload": {
                    "participant_identity": participant.get("identity"),
                    "participant_name": participant.get("name"),
                },
            },
        )
    
    return {"status": "success"}


async def handle_participant_left(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle participant_left event - track participant leaving."""
    room = event.get("room", {})
    participant = event.get("participant", {})
    room_name = room.get("name")
    participant_identity = participant.get("identity", "unknown")
    participant_kind = participant.get("kind", "unknown")
    
    if not room_name:
        return {"status": "ignored", "message": "Missing room name"}
    
    # LOG METADATA AVAILABILITY
    metadata_str = room.get("metadata")
    has_metadata = metadata_str is not None and metadata_str != ""
    try:
        metadata = json.loads(metadata_str) if isinstance(metadata_str, str) else (metadata_str or {})
        metadata_keys = list(metadata.keys()) if metadata else []
        agent_id_in_metadata = metadata.get("agent_id")
        print(f"📋 participant_left: Room '{room_name}', participant '{participant_identity}' ({participant_kind}) - metadata present: {has_metadata}, keys: {metadata_keys}, agent_id: {agent_id_in_metadata}")
    except (json.JSONDecodeError, TypeError):
        print(f"📋 participant_left: Room '{room_name}', participant '{participant_identity}' ({participant_kind}) - metadata present: {has_metadata}, parse failed")
    
    async with get_admin_scoped_client() as client:
        calls = await client.select(
            "calls",
            filters={"livekit_room_name": room_name},
            order="started_at.desc",
            limit=1,
        )
        
        if not calls:
            # Silently ignore - call may not exist if room_started failed
            return {"status": "ignored", "message": "Call not found"}
        
        call = calls[0]
        
        await client.insert(
            "call_events",
            {
                "call_id": str(call["call_id"]),
                "organization_id": str(call["organization_id"]),
                "event_type": "participant_left",
                "payload": {
                    "participant_identity": participant.get("identity"),
                    "participant_name": participant.get("name"),
                },
            },
        )
    
    return {"status": "success"}


async def handle_room_metadata_changed(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle room_metadata_changed event - log metadata updates.
    
    NOTE: This is a placeholder handler. LiveKit does not send room_metadata_changed
    as a webhook event - it's an SDK-side event (client-side only). This handler
    exists in case LiveKit adds this webhook event in the future, or if custom
    webhooks are configured.
    
    Expected event structure (if sent):
    {
        "event": "room_metadata_changed",
        "room": {
            "name": "room-name",
            "metadata": "...",  # New metadata (JSON string)
        },
        "old_metadata": "...",  # Old metadata (JSON string, optional)
    }
    """
    room = event.get("room", {})
    room_name = room.get("name", "unknown")
    new_metadata_str = room.get("metadata")
    old_metadata_str = event.get("old_metadata")
    
    print(f"🔄 room_metadata_changed: Room '{room_name}'")
    print(f"   Old metadata: {old_metadata_str}")
    print(f"   New metadata: {new_metadata_str}")
    
    # Try to parse metadata
    old_metadata = {}
    new_metadata = {}
    
    if old_metadata_str:
        try:
            old_metadata = json.loads(old_metadata_str) if isinstance(old_metadata_str, str) else (old_metadata_str or {})
            print(f"   Old metadata keys: {list(old_metadata.keys())}")
            print(f"   Old metadata agent_id: {old_metadata.get('agent_id')}")
        except (json.JSONDecodeError, TypeError) as e:
            print(f"   ⚠️  Failed to parse old metadata: {e}")
    
    if new_metadata_str:
        try:
            new_metadata = json.loads(new_metadata_str) if isinstance(new_metadata_str, str) else (new_metadata_str or {})
            print(f"   New metadata keys: {list(new_metadata.keys())}")
            print(f"   New metadata agent_id: {new_metadata.get('agent_id')}")
            
            # Check if agent_id appeared in new metadata (this is what we're waiting for!)
            if new_metadata.get("agent_id") and not old_metadata.get("agent_id"):
                print(f"   ✅ agent_id appeared in metadata: {new_metadata.get('agent_id')}")
        except (json.JSONDecodeError, TypeError) as e:
            print(f"   ⚠️  Failed to parse new metadata: {e}")
    
    # Log full event structure for debugging
    audit_logger.info(
        json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "room_metadata_changed",
            "room_name": room_name,
            "old_metadata_keys": list(old_metadata.keys()) if old_metadata else [],
            "new_metadata_keys": list(new_metadata.keys()) if new_metadata else [],
            "agent_id_in_old": old_metadata.get("agent_id") if old_metadata else None,
            "agent_id_in_new": new_metadata.get("agent_id") if new_metadata else None,
        })
    )
    
    return {"status": "success", "message": "Metadata change logged"}


async def handle_transcription_received(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle transcription_received event - log transcription segments.
    
    NOTE: This is a placeholder handler. LiveKit does not send transcription_received
    as a webhook event - it's an SDK-side event (client-side only). This handler
    exists in case LiveKit adds this webhook event in the future, or if custom
    webhooks are configured.
    
    Expected event structure (if sent):
    {
        "event": "transcription_received",
        "room": {
            "name": "room-name",
        },
        "segments": [
            {
                "text": "...",
                "start_time": 0.0,
                "end_time": 1.0,
                "speaker": 0,
                ...
            },
            ...
        ]
    }
    """
    room = event.get("room", {})
    room_name = room.get("name", "unknown")
    segments = event.get("segments", [])
    
    print(f"🔄 transcription_received: Room '{room_name}'")
    print(f"   Number of segments: {len(segments)}")
    
    if segments:
        first_segment = segments[0]
        last_segment = segments[-1]
        print(f"   First segment: {first_segment.get('text', '')[:50]}...")
        print(f"   Last segment: {last_segment.get('text', '')[:50]}...")
        print(f"   Time range: {first_segment.get('start_time', 0)}s - {last_segment.get('end_time', 0)}s")
        
        # Count speakers if available
        speakers = set()
        for segment in segments:
            speaker = segment.get("speaker")
            if speaker is not None:
                speakers.add(speaker)
        if speakers:
            print(f"   Speakers: {sorted(speakers)}")
    
    # Log full event structure for debugging
    audit_logger.info(
        json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "transcription_received",
            "room_name": room_name,
            "segment_count": len(segments),
            "has_segments": len(segments) > 0,
        })
    )
    
    return {"status": "success", "message": f"Transcription logged ({len(segments)} segments)"}


@router.post("/livekit")
async def livekit_webhook(request: Request):
    """
    Generic webhook endpoint for LiveKit events.
    
    This endpoint receives all LiveKit webhook events and dispatches them
    to appropriate handlers based on event type.
    
    Event types handled:
    - room_started: Create call record
    - room_finished: Update call status to completed
    - egress_started: Track recording start
    - egress_updated: Track recording progress
    - egress_ended: Update audio URL and submit to Deepgram
    - participant_joined: Track participant joining
    - participant_left: Track participant leaving
    - room_metadata_changed: Log metadata updates (for debugging)
    - transcription_received: Log transcription segments (for debugging)
    
    Note: Webhook signature validation can be added here for production use.
    """
    try:
        body = await request.json()
        event_type = body.get("event")
        event_id = body.get("id")
        created_at = body.get("createdAt")
        
        # Log incoming webhook event
        audit_logger.info(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "livekit_webhook_received",
                "event_type": event_type,
                "event_id": event_id,
                "created_at": created_at,
                "room_name": body.get("room", {}).get("name") if body.get("room") else None,
                "egress_id": body.get("egressInfo", {}).get("egressId") if body.get("egressInfo") else None,
            })
        )
        
        print(f"📥 Received LiveKit webhook: event={event_type}, id={event_id}, created_at={created_at}")
        
        if not event_type:
            error_msg = "Missing event type in webhook payload"
            print(f"⚠️  {error_msg}: {body}")
            audit_logger.error(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "livekit_webhook_error",
                    "error": error_msg,
                    "payload": str(body)[:500],  # Limit payload size in logs
                })
            )
            return {"status": "error", "message": error_msg}
        
        # Dispatch to appropriate handler
        handlers = {
            "room_started": handle_room_started,
            "room_finished": handle_room_finished,
            "egress_started": handle_egress_started,
            "egress_updated": handle_egress_updated,
            "egress_ended": handle_egress_ended,
            "participant_joined": handle_participant_joined,
            "participant_left": handle_participant_left,
            "room_metadata_changed": handle_room_metadata_changed,
            "transcription_received": handle_transcription_received,
        }
        
        handler = handlers.get(event_type)
        if handler:
            print(f"🔄 Processing {event_type} event...")
            start_time = datetime.utcnow()
            
            result = await handler(body)
            
            processing_time = (datetime.utcnow() - start_time).total_seconds()
            
            # Log handler result
            audit_logger.info(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "livekit_webhook_processed",
                    "event_type": event_type,
                    "event_id": event_id,
                    "status": result.get("status"),
                    "processing_time_seconds": round(processing_time, 3),
                    "result": result,
                })
            )
            
            status_emoji = "✅" if result.get("status") == "success" else "⚠️" if result.get("status") == "ignored" else "❌"
            print(f"{status_emoji} Processed {event_type} event: {result.get('status')} (took {processing_time:.3f}s)")
            
            return result
        else:
            # Unknown event type - log but don't fail
            warning_msg = f"Unhandled event type: {event_type}"
            print(f"ℹ️  {warning_msg}")
            audit_logger.warning(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "livekit_webhook_unhandled",
                    "event_type": event_type,
                    "event_id": event_id,
                    "message": warning_msg,
                })
            )
            return {"status": "ignored", "message": warning_msg}
    
    except json.JSONDecodeError as e:
        error_msg = f"Invalid JSON in webhook payload: {str(e)}"
        print(f"❌ {error_msg}")
        audit_logger.error(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "livekit_webhook_error",
                "error": error_msg,
                "error_type": "JSONDecodeError",
            })
        )
        return {"status": "error", "message": error_msg}
    except Exception as e:
        error_msg = f"Error processing LiveKit webhook: {str(e)}"
        print(f"❌ {error_msg}")
        audit_logger.error(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "livekit_webhook_error",
                "error": error_msg,
                "error_type": type(e).__name__,
                "traceback": str(e),
            })
        )
        # Return 200 to prevent LiveKit from retrying
        return {"status": "error", "message": error_msg}


@router.post("/deepgram/transcript/{call_id}")
async def deepgram_transcript_webhook(call_id: str, request: Request):
    """
    Webhook endpoint for Deepgram transcript completion.
    
    This endpoint receives transcription results from Deepgram.
    After saving the transcript, it automatically triggers summary generation.
    
    Expected payload structure (see Deepgram callback documentation):
    {
        "metadata": {
            "request_id": "...",
            ...
        },
        "results": {
            "channels": [...],
            "utterances": [...],
            ...
        }
    }
    
    The call_id is passed as a path parameter in the callback URL to avoid
    Deepgram's "Invalid query string" error when callback URLs contain query parameters.
    """
    try:
        body = await request.json()
        
        metadata = body.get("metadata", {})
        request_id = metadata.get("request_id")
        results = body.get("results", {})
        call_id_param = call_id  # Now from path parameter instead of query param
        
        # Log incoming Deepgram webhook
        audit_logger.info(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "deepgram_webhook_received",
                "request_id": request_id,
                "call_id": call_id_param,
                "metadata_duration": metadata.get("duration"),
            })
        )
        
        print(f"📥 Received Deepgram webhook: request_id={request_id}, call_id={call_id_param}")
        
        if not request_id:
            error_msg = "Missing request_id in Deepgram webhook"
            print(f"⚠️  {error_msg}: {body}")
            audit_logger.error(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "deepgram_webhook_error",
                    "error": error_msg,
                    "payload_keys": list(body.keys()),
                })
            )
            return {"status": "error", "message": error_msg}
        
        async with get_admin_scoped_client() as client:
            matching_call = None
            
            if call_id_param:
                calls = await client.select(
                    "calls",
                    filters={"call_id": call_id_param},
                    limit=1,
                )
                if calls:
                    matching_call = calls[0]
            else:
                # Fallback: Find by request_id from events
                all_calls = await client.select(
                    "calls",
                    filters={"final_transcript_id": None},
                    order="started_at.desc",
                )
                
                for call in all_calls:
                    events = await client.select(
                        "call_events",
                        filters={
                            "call_id": str(call["call_id"]),
                            "event_type": "deepgram_submitted",
                        },
                        limit=1,
                    )
                    if events and events[0].get("payload", {}).get("request_id") == request_id:
                        matching_call = call
                        break
            
            if not matching_call:
                error_msg = f"No matching call found for Deepgram request_id: {request_id}, call_id: {call_id_param}"
                print(f"⚠️  {error_msg}")
                audit_logger.error(
                    json.dumps({
                        "timestamp": datetime.utcnow().isoformat(),
                        "event": "deepgram_webhook_error",
                        "error": error_msg,
                        "request_id": request_id,
                        "call_id": call_id_param,
                    })
                )
                return {"status": "error", "message": "Call not found"}
            
            call = matching_call
            call_id_str = str(call["call_id"])
            organization_id = call["organization_id"]
            
            print(f"🔄 Processing Deepgram transcript for call {call_id_str}...")
            start_time = datetime.utcnow()
            
            # Extract only paragraphs data for storage
            # Structure: results.channels[0].alternatives[0].paragraphs
            paragraphs_data = None
            confidence = None
            
            if results.get("channels"):
                channel = results["channels"][0]
                if channel.get("alternatives"):
                    alt = channel["alternatives"][0]
                    confidence = alt.get("confidence")
                    # Extract only the paragraphs object (contains paragraphs array and transcript string)
                    paragraphs_data = alt.get("paragraphs")
            
            if not paragraphs_data:
                raise Exception("No paragraphs data found in Deepgram response")
            
            # Store only the paragraphs data (paragraphs array + transcript string)
            # This makes it easier for frontend to consume and avoids storing unnecessary data
            transcripts = await client.insert(
                "call_transcripts",
                {
                    "call_id": call_id_str,
                    "organization_id": str(organization_id),
                    "transcript_type": "final",
                    "provider": "deepgram-batch",
                    "content": paragraphs_data,  # Only paragraphs data, not full results
                    "confidence": confidence,
                },
            )
            
            if not transcripts:
                raise Exception("Failed to create transcript record")
            
            transcript_id = transcripts[0]["transcript_id"]
            
            await client.update(
                "calls",
                {"call_id": call_id_str},
                {"final_transcript_id": str(transcript_id)},
            )
            
            await client.insert(
                "call_events",
                {
                    "call_id": call_id_str,
                    "organization_id": str(organization_id),
                    "event_type": "final_transcript_ready",
                    "payload": {
                        "transcript_id": str(transcript_id),
                        "request_id": request_id,
                    },
                },
            )
            
            processing_time = (datetime.utcnow() - start_time).total_seconds()
            
            audit_logger.info(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "final_transcript_completed",
                    "call_id": call_id_str,
                    "organization_id": str(organization_id),
                    "transcript_id": str(transcript_id),
                    "request_id": request_id,
                    "confidence": confidence,
                    "processing_time_seconds": round(processing_time, 3),
                })
            )
            
            print(f"✅ Processed Deepgram transcript for call {call_id_str}: transcript_id={transcript_id}, confidence={confidence}, took {processing_time:.3f}s")
        
        # =================================================================
        # TRIGGER SUMMARY GENERATION (async, don't block webhook response)
        # =================================================================
        # Run summary generation in background so we don't delay the webhook response
        asyncio.create_task(_generate_summary_background(call_id_str))
        
        return {"status": "success", "transcript_id": str(transcript_id)}
    
    except json.JSONDecodeError as e:
        error_msg = f"Invalid JSON in Deepgram webhook payload: {str(e)}"
        print(f"❌ {error_msg}")
        audit_logger.error(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "deepgram_webhook_error",
                "error": error_msg,
                "error_type": "JSONDecodeError",
            })
        )
        return {"status": "error", "message": error_msg}
    except Exception as e:
        error_msg = f"Error processing Deepgram webhook: {str(e)}"
        print(f"❌ {error_msg}")
        audit_logger.error(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "deepgram_webhook_error",
                "error": error_msg,
                "error_type": type(e).__name__,
                "traceback": str(e),
            })
        )
        return {"status": "error", "message": error_msg}


async def _generate_summary_background(call_id: str):
    """
    Background task to generate summary after transcript is saved.
    
    This runs asynchronously so it doesn't block the webhook response.
    """
    try:
        print(f"🧠 Starting summary generation for call {call_id}...")
        success, message, summary = await generate_call_summary(call_id)
        
        if success:
            print(f"✅ Summary generated for call {call_id}: {summary[:100] if summary else 'N/A'}...")
        else:
            print(f"⚠️ Summary generation failed for call {call_id}: {message}")
            
    except Exception as e:
        print(f"❌ Error in background summary generation for call {call_id}: {e}")
        audit_logger.error(
            json.dumps({
                "timestamp": datetime.utcnow().isoformat(),
                "event": "summary_generation_error",
                "call_id": call_id,
                "error": str(e),
            })
        )


# =============================================================================
# SUMMARY GENERATION ENDPOINT (Manual trigger)
# =============================================================================

@router.post("/calls/{call_id}/generate-summary", response_model=SummaryResponse, tags=["calls"])
async def generate_summary_endpoint(
    call_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("call:read")),
):
    """
    Manually trigger summary generation for a call.
    
    Use this endpoint to:
    - Regenerate a summary if the previous one was unsatisfactory
    - Generate a summary if the automatic trigger failed
    - Generate summary from rough transcript if final transcript is not available
    
    The endpoint will:
    1. Check for final_transcript_id first, then rough_transcript_id
    2. Fetch the transcript content
    3. Send to OpenAI for summary generation
    4. Update the call record with the new summary
    5. Broadcast WebSocket event for real-time UI update
    
    Returns:
        SummaryResponse with success status, message, and generated summary
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    call_id_str = str(call_id)
    
    # Verify call belongs to user's organization
    async with get_admin_scoped_client() as client:
        calls = await client.select(
            "calls",
            filters={"call_id": call_id_str},
            limit=1,
        )
        
        if not calls:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Call not found: {call_id_str}",
            )
        
        call = calls[0]
        if str(call["organization_id"]) != str(user.organization_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Call does not belong to your organization",
            )
    
    # Generate summary
    success, message, summary = await generate_call_summary(call_id_str)
    
    if not success:
        # Return error but don't raise exception (client should handle this)
        return SummaryResponse(
            success=False,
            message=message,
            call_id=call_id_str,
            summary=None,
            transcript_type=None,
            generated_at=None,
        )
    
    # Get transcript type for response
    transcript_type = "final" if call.get("final_transcript_id") else "rough"
    
    return SummaryResponse(
        success=True,
        message=message,
        call_id=call_id_str,
        summary=summary,
        transcript_type=transcript_type,
        generated_at=datetime.utcnow().isoformat(),
    )


@router.get("/calls/{call_id}/summary", response_model=SummaryResponse, tags=["calls"])
async def get_call_summary(
    call_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("call:read")),
):
    """
    Get the summary for a call.
    
    Returns the cached summary if available, otherwise fetches from database.
    If no summary exists, returns success=false with appropriate message.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    call_id_str = str(call_id)
    org_id = str(user.organization_id)
    
    # Try to get cached summary
    summary = await get_cached_summary(call_id_str, org_id)
    
    if summary:
        return SummaryResponse(
            success=True,
            message="Summary retrieved successfully",
            call_id=call_id_str,
            summary=summary,
            transcript_type=None,  # Not included in cached response
            generated_at=None,
        )
    
    # Check if call exists and belongs to organization
    async with get_admin_scoped_client() as client:
        calls = await client.select(
            "calls",
            filters={"call_id": call_id_str},
            limit=1,
        )
        
        if not calls:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Call not found: {call_id_str}",
            )
        
        call = calls[0]
        if str(call["organization_id"]) != org_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Call does not belong to your organization",
            )
        
        # Check if summary exists in DB
        if call.get("summary"):
            return SummaryResponse(
                success=True,
                message="Summary retrieved successfully",
                call_id=call_id_str,
                summary=call["summary"],
                transcript_type=None,
                generated_at=None,
            )
    
    # No summary available
    return SummaryResponse(
        success=False,
        message="No summary available for this call. Use POST to generate one.",
        call_id=call_id_str,
        summary=None,
        transcript_type=None,
        generated_at=None,
    )
