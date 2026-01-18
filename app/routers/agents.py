"""Agent routes with caching and real-time updates."""
import logging
from typing import Optional
from uuid import UUID
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status, Query
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.location_access import build_location_filters, ensure_location_access
from app.auth.api_key import verify_agent_api_key
from app.schemas.agent import Agent, AgentCreate, AgentUpdate
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit
from app.utils.websocket_manager import manager as ws_manager
from app.utils.cache import (
    _cache,
    entity_cache_key,
    invalidate_agents_cache,
    CACHE_TTL,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agents", tags=["agents"])


# =============================================================================
# AGENT ENDPOINT SCHEMAS
# =============================================================================

class AgentConfigOrganization(BaseModel):
    """Organization details for agent config."""
    name: Optional[str] = None
    timezone: Optional[str] = None
    transfer_number: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    email: Optional[str] = None


class AgentConfigLocation(BaseModel):
    """Location details for agent config."""
    name: Optional[str] = None
    timezone: Optional[str] = None
    phone_number: Optional[str] = None
    address: Optional[str] = None
    email: Optional[str] = None


class AgentConfigResponse(BaseModel):
    """Response for agent config endpoint."""
    agent_id: str
    organization_id: str
    location_id: Optional[str] = None
    system_prompt: Optional[str] = None
    first_message: Optional[str] = None
    voice_id: Optional[str] = None
    agent_name: Optional[str] = None
    office_name: Optional[str] = None
    organization: AgentConfigOrganization
    location: Optional[AgentConfigLocation] = None


# =============================================================================
# AGENT CONFIG ENDPOINT
# =============================================================================

@router.get(
    "/agent/config",
    response_model=AgentConfigResponse,
    dependencies=[Depends(verify_agent_api_key)],
    tags=["agent"],
)
async def get_agent_config(
    agent_id: str = Query(..., description="Agent ID"),
):
    """
    Get agent configuration and organization details at call start.
    
    **Authentication:** Requires X-API-Key header with valid agent API key.
    
    **Use Case:** Called at the start of each call to get:
    - Agent's system prompt and first message
    - Voice ID for TTS
    - Organization details (name, timezone, transfer number)
    
    This eliminates the need for the agent to directly query Supabase.
    """
    async with get_admin_scoped_client() as client:
        # Fetch agent
        agents = await client.select(
            "agents",
            filters={"agent_id": agent_id},
            limit=1,
        )
        
        if not agents:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Agent '{agent_id}' not found",
            )
        
        agent = agents[0]
        org_id = agent.get("organization_id")
        location_id = agent.get("location_id")
        if not location_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Agent is missing location_id. Each agent must be assigned to a single location.",
            )
        
        # Fetch organization details
        org_data = AgentConfigOrganization()
        if org_id:
            orgs = await client.select(
                "organizations",
                filters={"organization_id": str(org_id)},
                limit=1,
            )
            if orgs:
                org = orgs[0]
                org_data = AgentConfigOrganization(
                    name=org.get("name"),
                    timezone=org.get("timezone"),
                    transfer_number=org.get("transfer_number"),
                    phone=org.get("phone"),
                    address=org.get("address"),
                    email=org.get("email"),
                )
        
        location_data = AgentConfigLocation()
        if location_id:
            locations = await client.select(
                "locations",
                filters={"location_id": str(location_id), "organization_id": str(org_id)},
                limit=1,
            )
            if locations:
                location = locations[0]
                location_data = AgentConfigLocation(
                    name=location.get("name"),
                    timezone=location.get("timezone"),
                    phone_number=location.get("phone_number"),
                    address=location.get("address"),
                    email=location.get("email"),
                )

        # Set default voice_id if not present
        voice_id = agent.get("voice_id")
        if not voice_id:
            voice_id = "alloy"  # Default voice ID
            # Optionally update the agent in the database with default voice_id
            # (commented out to avoid side effects on read endpoint)
            # await client.update(
            #     "agents",
            #     {"agent_id": agent_id},
            #     {"voice_id": voice_id},
            # )
        
        return AgentConfigResponse(
            agent_id=agent["agent_id"],
            organization_id=str(org_id) if org_id else "",
            location_id=str(location_id) if location_id else None,
            system_prompt=agent.get("system_prompt"),
            first_message=agent.get("first_message"),
            voice_id=voice_id,
            agent_name=agent.get("agent_name"),
            office_name=agent.get("office_name"),
            organization=org_data,
            location=location_data,
        )


# =============================================================================
# USER ENDPOINTS
# =============================================================================


@router.get("", response_model=list[Agent])
async def list_agents(
    location_id: Optional[UUID] = Query(None, description="Filter by location ID"),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("agent:read")),
):
    """
    List agents for the current organization.
    
    **Query Parameters:**
    - `location_id`: Optional. Filter agents by specific location. If not provided:
      - Owners/Admins: See agents from all locations
      - Others: See agents from their assigned locations only
    
    Response is cached for 5 minutes. Cache is invalidated when agents are
    created, updated, or deleted. WebSocket events are broadcast for real-time updates.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    location_id_str = str(location_id) if location_id else None
    
    # Build cache key with location_id to avoid cross-location cache pollution
    cache_key = entity_cache_key("agents", org_id, suffix="list", location_id=location_id_str)
    
    # Try cache first
    cached_data = await _cache.get(cache_key)
    if cached_data is not None:
        logger.debug(f"Cache hit: agents list for org {org_id}, location {location_id_str}")
        return cached_data

    # Cache miss - fetch from database
    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(user, client, location_id_str)
        filters = {"organization_id": user.organization_id, **location_filters}
        agents = await client.select(
            "agents",
            filters=filters,
            order="created_at.desc",
        )

    result = [Agent(**agent) for agent in agents]
    
    # Cache the result
    await _cache.set(cache_key, result, CACHE_TTL["agents"])
    
    return result


@router.get("/by-location/{location_id}", response_model=Optional[Agent])
async def get_agent_by_location(
    location_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("agent:read")),
):
    """
    Get the agent for a specific location.
    
    **Use Case:** Frontend can call this when switching locations to get the agent
    configuration for that location. Returns None if no agent exists for the location.
    
    **Query Parameters:**
    - `location_id`: Required. The location to get the agent for.
    
    **Response:**
    - Returns the agent if one exists for the location
    - Returns None if no agent exists for the location (frontend should handle creating one)
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    location_id_str = str(location_id)
    
    # Build cache key with location_id
    cache_key = entity_cache_key("agents", org_id, suffix=f"by_location:{location_id_str}", location_id=location_id_str)
    
    # Try cache first
    cached_data = await _cache.get(cache_key)
    if cached_data is not None:
        logger.debug(f"Cache hit: agent for location {location_id_str}")
        return cached_data

    async with get_user_scoped_client(user.access_token) as client:
        # Verify user has access to this location
        await ensure_location_access(user, client, location_id_str)
        
        # Fetch agent for this location
        agents = await client.select(
            "agents",
            filters={
                "organization_id": user.organization_id,
                "location_id": location_id_str,
            },
            limit=1,
            order="created_at.desc",  # Get most recently created if multiple exist
        )

    result = Agent(**agents[0]) if agents else None
    
    # Cache the result (even if None, to avoid repeated queries)
    await _cache.set(cache_key, result, CACHE_TTL["agents"])
    
    return result


@router.get("/{agent_id}", response_model=Agent)
async def get_agent(
    agent_id: str,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("agent:read")),
):
    """
    Get a specific agent.
    
    Response is cached. Cache is invalidated when the agent is updated or deleted.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    cache_key = entity_cache_key("agents", org_id, agent_id)
    
    # Try cache first
    cached_data = await _cache.get(cache_key)
    if cached_data is not None:
        logger.debug(f"Cache hit: agent {agent_id}")
        return cached_data

    async with get_user_scoped_client(user.access_token) as client:
        agents = await client.select(
            "agents",
            filters={"agent_id": agent_id, "organization_id": user.organization_id},
            limit=1,
        )
        if agents:
            agent_location_id = str(agents[0].get("location_id"))
            if agent_location_id:
                await ensure_location_access(user, client, agent_location_id)

    if not agents:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found"
        )

    result = Agent(**agents[0])
    
    # Cache the result
    await _cache.set(cache_key, result, CACHE_TTL["agents"])
    
    return result


@router.post("", response_model=Agent, status_code=status.HTTP_201_CREATED)
async def create_agent(
    data: AgentCreate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("agent:write")),
):
    """Create a new agent."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    # Generate agent_id (format: org_id-agent_name-slug)
    import uuid
    agent_id = f"{user.organization_id}-{uuid.uuid4().hex[:8]}"

    async with get_user_scoped_client(user.access_token) as client:
        await ensure_location_access(user, client, str(data.location_id))
        agents = await client.insert(
            "agents",
            {
                "agent_id": agent_id,
                "organization_id": user.organization_id,
                **data.model_dump(),
            },
        )

    if not agents:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create agent",
        )

    log_audit(user, "/agents", "create", "agent", agent_id)

    # Invalidate cache - new agent should appear in list
    await invalidate_agents_cache(str(user.organization_id))

    # Broadcast WebSocket event for real-time updates
    agent_data = agents[0]
    await ws_manager.broadcast_event(
        organization_id=str(user.organization_id),
        event_type="agent_created",
        data={
            "agent_id": agent_data["agent_id"],
            "agent_name": agent_data.get("agent_name"),
            "office_name": agent_data.get("office_name"),
            "system_prompt": agent_data.get("system_prompt"),
            "first_message": agent_data.get("first_message"),
            "voice_id": agent_data.get("voice_id"),
            "location_id": str(agent_data.get("location_id")),
        },
        entity_type="agent",
        entity_id=agent_data["agent_id"],
        location_id=str(agent_data.get("location_id")),
        broadcast_scope="location",
    )

    return Agent(**agents[0])


@router.patch("/{agent_id}", response_model=Agent)
async def update_agent(
    agent_id: str,
    data: AgentUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("agent:write")),
):
    """Update an agent."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    update_data = data.model_dump(exclude_unset=True)

    async with get_user_scoped_client(user.access_token) as client:
        if data.location_id:
            await ensure_location_access(user, client, str(data.location_id))
        agents = await client.update(
            "agents",
            {"agent_id": agent_id, "organization_id": user.organization_id},
            update_data,
        )

    if not agents:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found"
        )

    log_audit(
        user,
        f"/agents/{agent_id}",
        "update",
        "agent",
        agent_id,
        {"updated_fields": list(update_data.keys())},
    )

    # Invalidate cache - updated agent data should be fresh
    await invalidate_agents_cache(str(user.organization_id), agent_id)

    # Broadcast WebSocket event for real-time updates
    agent_data = agents[0]
    await ws_manager.broadcast_event(
        organization_id=str(user.organization_id),
        event_type="agent_updated",
        data={
            "agent_id": agent_data["agent_id"],
            "agent_name": agent_data.get("agent_name"),
            "office_name": agent_data.get("office_name"),
            "system_prompt": agent_data.get("system_prompt"),
            "first_message": agent_data.get("first_message"),
            "voice_id": agent_data.get("voice_id"),
            "changes": list(update_data.keys()),
            "location_id": str(agent_data.get("location_id")),
        },
        entity_type="agent",
        entity_id=agent_data["agent_id"],
        location_id=str(agent_data.get("location_id")),
        broadcast_scope="location",
    )

    return Agent(**agents[0])

