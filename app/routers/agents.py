"""Agent routes with caching and real-time updates."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.schemas.agent import Agent, AgentCreate, AgentUpdate
from app.supabase.client import get_user_scoped_client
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


@router.get("", response_model=list[Agent])
async def list_agents(
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("agent:read")),
):
    """
    List agents for the current organization.
    
    Response is cached for 5 minutes. Cache is invalidated when agents are
    created, updated, or deleted. WebSocket events are broadcast for real-time updates.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    cache_key = entity_cache_key("agents", org_id, suffix="list")
    
    # Try cache first
    cached_data = await _cache.get(cache_key)
    if cached_data is not None:
        logger.debug(f"Cache hit: agents list for org {org_id}")
        return cached_data

    # Cache miss - fetch from database
    async with get_user_scoped_client(user.access_token) as client:
        agents = await client.select(
            "agents",
            filters={"organization_id": user.organization_id},
            order="created_at.desc",
        )

    result = [Agent(**agent) for agent in agents]
    
    # Cache the result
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
        )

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
        },
        entity_type="agent",
        entity_id=agent_data["agent_id"],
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
        },
        entity_type="agent",
        entity_id=agent_data["agent_id"],
    )

    return Agent(**agents[0])

