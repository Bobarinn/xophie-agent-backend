"""WebSocket routes for real-time updates."""
import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, status
from app.auth.deps import get_current_user_context, UserContext
from app.auth.jwt import verify_jwt
from app.utils.websocket_manager import manager
from app.utils.rate_limiter import RateLimitRule, get_rate_limiter
from app.config import settings

router = APIRouter(prefix="/ws", tags=["websocket"])


@router.websocket("/updates")
async def websocket_updates(websocket: WebSocket):
    """
    WebSocket endpoint for real-time updates.
    
    Clients should connect with a Bearer token in the query parameter or header.
    Format: ws://localhost:8000/ws/updates?token=your_jwt_token
    
    Once connected, clients will receive event messages in JSON format:
    {
        "type": "event",
        "event": "appointment_created",
        "entity_type": "appointment",
        "entity_id": "uuid",
        "data": { ... },
        "timestamp": 1234567890.0
    }
    """
    # Accept the WebSocket connection first (required before any operations)
    await websocket.accept()
    
    rate_limiter = get_rate_limiter()

    try:
        # Get token from query parameters
        token = websocket.query_params.get("token")
        location_id = websocket.query_params.get("location_id")
        
        if not token:
            # Try to get from headers (some clients send it this way)
            auth_header = websocket.headers.get("authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
        
        if not token:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing authentication token")
            return

        # Verify JWT token
        payload = await verify_jwt(token)
        user_id = payload.get("sub")
        
        if not user_id:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token: missing user ID")
            return

        # Get user context to obtain organization_id
        # Note: We need to load the profile to get organization_id
        from app.supabase.client import get_admin_scoped_client
        
        organization_id = None
        user_role = None
        async with get_admin_scoped_client() as client:
            profiles = await client.select(
                "profiles",
                filters={"id": user_id},
                select="organization_id,role",
            )
            if profiles and profiles[0].get("organization_id"):
                organization_id = str(profiles[0]["organization_id"])
                user_role = profiles[0].get("role")

        if not organization_id:
            await websocket.close(
                code=status.WS_1008_POLICY_VIOLATION,
                reason="User does not belong to an organization"
            )
            return

        # Validate location access if location_id provided
        if location_id and user_role not in {"owner", "admin"}:
            async with get_admin_scoped_client() as client:
                access = await client.select(
                    "user_location_access",
                    filters={"user_id": user_id, "location_id": location_id},
                    limit=1,
                )
                if not access:
                    await websocket.close(
                        code=status.WS_1008_POLICY_VIOLATION,
                        reason="Location access denied"
                    )
                    return

        if rate_limiter.enabled:
            client_ip = websocket.client.host if websocket.client else "unknown"
            connection_rules = [
                RateLimitRule(
                    name="ws_conn_ip",
                    limit=settings.rate_limit_ws_connections_per_minute,
                    window_seconds=settings.rate_limit_window_seconds,
                    key_type="ip",
                ),
                RateLimitRule(
                    name="ws_conn_user",
                    limit=settings.rate_limit_ws_connections_per_minute,
                    window_seconds=settings.rate_limit_window_seconds,
                    key_type="user",
                ),
            ]
            for rule in connection_rules:
                key = client_ip if rule.key_type == "ip" else user_id
                outcome = await rate_limiter.check_ws(rule, key)
                if outcome.limited:
                    await websocket.close(
                        code=status.WS_1008_POLICY_VIOLATION,
                        reason="WebSocket rate limit exceeded",
                    )
                    return

        # Add to connection manager (connection already accepted above)
        await manager.connect(websocket, organization_id, location_id)

        # Send welcome message
        try:
            await websocket.send_json({
                "type": "connection",
                "status": "connected",
                "organization_id": organization_id,
                "location_id": location_id,
                "message": "Connected to real-time updates",
            })
            print(f"✅ WebSocket connected for organization {organization_id}")
        except Exception as e:
            # Client disconnected before we could send welcome message
            error_type = type(e).__name__
            error_msg = str(e) if str(e) else repr(e)
            print(f"⚠️  Client disconnected before welcome message (user_id={user_id[:8]}...): {error_type}: {error_msg}")
            manager.disconnect(websocket)
            return

        # Keep connection alive and handle incoming messages
        try:
            while True:
                # Wait for messages from client (ping/pong, or other messages)
                data = await websocket.receive_text()

                if rate_limiter.enabled:
                    client_ip = websocket.client.host if websocket.client else "unknown"
                    message_rules = [
                        RateLimitRule(
                            name="ws_msg_ip",
                            limit=settings.rate_limit_ws_messages_per_minute,
                            window_seconds=settings.rate_limit_window_seconds,
                            key_type="ip",
                        ),
                        RateLimitRule(
                            name="ws_msg_user",
                            limit=settings.rate_limit_ws_messages_per_minute,
                            window_seconds=settings.rate_limit_window_seconds,
                            key_type="user",
                        ),
                    ]
                    for rule in message_rules:
                        key = client_ip if rule.key_type == "ip" else user_id
                        outcome = await rate_limiter.check_ws(rule, key)
                        if outcome.limited:
                            await websocket.close(
                                code=status.WS_1008_POLICY_VIOLATION,
                                reason="WebSocket message rate limit exceeded",
                            )
                            return
                
                # Handle ping messages (keep-alive)
                if data == "ping":
                    await websocket.send_text("pong")
                else:
                    # Echo back or handle other message types
                    try:
                        message = json.loads(data)
                        if message.get("type") == "ping":
                            await websocket.send_json({"type": "pong"})
                    except json.JSONDecodeError:
                        pass  # Ignore invalid JSON

        except WebSocketDisconnect:
            manager.disconnect(websocket)
        except Exception as e:
            print(f"WebSocket error: {e}")
            manager.disconnect(websocket)

    except Exception as e:
        print(f"WebSocket authentication error: {e}")
        try:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason=str(e))
        except:
            pass  # Connection may already be closed


# Import this function to broadcast events from other routers
from app.utils.websocket_manager import manager as ws_manager

def broadcast_event(
    organization_id: str,
    event_type: str,
    data: dict,
    entity_type: str | None = None,
    entity_id: str | None = None,
    location_id: str | None = None,
    broadcast_scope: str = "organization",
):
    """
    Helper function to broadcast events to an organization.
    
    This can be called from any router to send real-time updates.
    
    Example:
        from app.routers.websocket import broadcast_event
        
        # After creating an appointment
        broadcast_event(
            organization_id=user.organization_id,
            event_type="appointment_created",
            data={"appointment_id": str(appointment_id), ...},
            entity_type="appointment",
            entity_id=str(appointment_id),
        )
    """
    # Use asyncio to schedule the broadcast (since this might be called from sync context)
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # If loop is already running, schedule as a task
            asyncio.create_task(
                ws_manager.broadcast_event(
                    organization_id,
                    event_type,
                    data,
                    entity_type,
                    entity_id,
                    location_id=location_id,
                    broadcast_scope=broadcast_scope,
                )
            )
        else:
            # If no loop is running, run it
            loop.run_until_complete(
                ws_manager.broadcast_event(
                    organization_id,
                    event_type,
                    data,
                    entity_type,
                    entity_id,
                    location_id=location_id,
                    broadcast_scope=broadcast_scope,
                )
            )
    except RuntimeError:
        # No event loop, create one
        asyncio.run(
            ws_manager.broadcast_event(
                organization_id,
                event_type,
                data,
                entity_type,
                entity_id,
                location_id=location_id,
                broadcast_scope=broadcast_scope,
            )
        )

