"""Location routes."""
import logging
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID
from typing import List
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.schemas.location import Location, LocationCreate, LocationUpdate
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.cache import _cache, entity_cache_key, CACHE_TTL, invalidate_agents_cache
from app.utils.logging import log_audit
from app.utils.websocket_manager import manager as ws_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/locations", tags=["locations"])


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

async def create_default_agent_for_location(
    organization_id: str,
    location_id: str,
    location_name: str,
    organization_name: str,
) -> str:
    """
    Create a default agent for a location with default values.
    
    Returns:
        agent_id: The created agent's ID
    """
    # Generate agent_id (format: org_id-random-hex)
    agent_id = f"{organization_id}-{uuid.uuid4().hex[:8]}"
    
    # Default agent values
    agent_name = f"{location_name} Assistant"
    office_name = organization_name or location_name
    system_prompt = "You are a helpful dental office assistant. Be friendly and professional. Help patients schedule appointments and answer questions about services."
    first_message = "Hello! Thank you for calling. How can I help you today?"
    default_voice_id = "alloy"  # Default voice ID
    
    async with get_admin_scoped_client() as client:
        agents = await client.insert(
            "agents",
            {
                "agent_id": agent_id,
                "organization_id": organization_id,
                "location_id": location_id,
                "agent_name": agent_name,
                "office_name": office_name,
                "system_prompt": system_prompt,
                "first_message": first_message,
                "voice_id": default_voice_id,
            },
        )
        
        if not agents:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create default agent for location",
            )
        
        logger.info(f"✅ Created default agent {agent_id} for location {location_id}")
        return agent_id


@router.get("", response_model=List[Location])
async def list_locations(
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("location:read")),
):
    """List locations for the current organization."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    cache_key = entity_cache_key("locations", org_id)
    cached = await _cache.get(cache_key)
    if cached is not None:
        return cached

    async with get_user_scoped_client(user.access_token) as client:
        locations = await client.select(
            "locations",
            filters={"organization_id": org_id},
            order="name.asc",
        )

    await _cache.set(cache_key, locations, CACHE_TTL.get("locations", 600))
    return locations


@router.get("/{location_id}", response_model=Location)
async def get_location(
    location_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("location:read")),
):
    """Get a specific location."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    cache_key = entity_cache_key("locations", org_id, entity_id=str(location_id))
    cached = await _cache.get(cache_key)
    if cached is not None:
        return cached

    async with get_user_scoped_client(user.access_token) as client:
        locations = await client.select(
            "locations",
            filters={
                "organization_id": org_id,
                "location_id": str(location_id),
            },
            limit=1,
        )
    if not locations:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Location not found",
        )
    location = locations[0]
    await _cache.set(cache_key, location, CACHE_TTL.get("locations", 600))
    return location


@router.post("", response_model=Location, status_code=status.HTTP_201_CREATED)
async def create_location(
    data: LocationCreate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("location:write")),
):
    """Create a new location (owner/admin only)."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    if user.role not in {"owner", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners/admins can create locations",
        )

    org_id = str(user.organization_id)
    
    # Get organization name for agent creation
    org_name = None
    async with get_user_scoped_client(user.access_token) as client:
        orgs = await client.select(
            "organizations",
            filters={"organization_id": org_id},
            limit=1,
        )
        if orgs:
            org_name = orgs[0].get("name")
    
    async with get_user_scoped_client(user.access_token) as client:
        created = await client.insert(
            "locations",
            {
                "organization_id": org_id,
                **data.model_dump(),
            },
        )
    if not created:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create location",
        )
    location = created[0]
    location_id = str(location["location_id"])
    location_name = location.get("name", "Location")

    # Automatically create default agent for this location
    try:
        agent_id = await create_default_agent_for_location(
            organization_id=org_id,
            location_id=location_id,
            location_name=location_name,
            organization_name=org_name,
        )
        
        # Invalidate agents cache
        await invalidate_agents_cache(org_id)
        
        # Broadcast agent created event
        await ws_manager.broadcast_event(
            organization_id=org_id,
            event_type="agent_created",
            data={
                "agent_id": agent_id,
                "agent_name": f"{location_name} Assistant",
                "office_name": org_name or location_name,
                "location_id": location_id,
                "source": "auto_created_with_location",
            },
            entity_type="agent",
            entity_id=agent_id,
            location_id=location_id,
            broadcast_scope="location",
        )
        
        logger.info(f"✅ Auto-created agent {agent_id} for location {location_id}")
    except Exception as e:
        logger.error(f"Failed to create default agent for location {location_id}: {e}", exc_info=True)
        # Don't fail location creation if agent creation fails - log error and continue
        # The user can manually create an agent later if needed

    await _cache.delete(entity_cache_key("locations", org_id))
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="location_created",
        data={"location_id": location_id},
        entity_type="location",
        entity_id=location_id,
    )
    log_audit(user, "/locations", "create", "location", location_id)
    
    # Send location creation notification (background task)
    # Get owner email for notification
    owner_email = None
    try:
        async with get_user_scoped_client(user.access_token) as client:
            profiles = await client.select(
                "profiles",
                filters={"organization_id": org_id, "role": "owner"},
                limit=1,
            )
            if profiles:
                owner_email = profiles[0].get("email")
    except Exception as e:
        logger.warning(f"Failed to fetch owner email for location notification: {e}")
    
    if owner_email:
        from app.utils.event_notifications import trigger_location_created_notification_background
        trigger_location_created_notification_background(
            organization_id=org_id,
            location_id=location_id,
            location_name=location_name,
            owner_email=owner_email,
        )
    
    return location


@router.patch("/{location_id}", response_model=Location)
async def update_location(
    location_id: UUID,
    data: LocationUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("location:write")),
):
    """Update a location (owner/admin only)."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    if user.role not in {"owner", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners/admins can update locations",
        )

    org_id = str(user.organization_id)
    updates = {k: v for k, v in data.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided to update",
        )

    async with get_user_scoped_client(user.access_token) as client:
        updated = await client.update(
            "locations",
            filters={"organization_id": org_id, "location_id": str(location_id)},
            data=updates,
        )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Location not found",
        )
    location = updated[0]

    await _cache.delete(entity_cache_key("locations", org_id))
    await _cache.delete(entity_cache_key("locations", org_id, entity_id=str(location_id)))
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="location_updated",
        data={"location_id": str(location_id), **updates},
        entity_type="location",
        entity_id=str(location_id),
    )
    log_audit(user, f"/locations/{location_id}", "update", "location", str(location_id))
    return location


@router.delete("/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_location(
    location_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("location:delete")),
):
    """Delete a location (owner/admin only)."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    if user.role not in {"owner", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners/admins can delete locations",
        )

    org_id = str(user.organization_id)
    async with get_user_scoped_client(user.access_token) as client:
        deleted = await client.delete(
            "locations",
            filters={"organization_id": org_id, "location_id": str(location_id)},
        )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Location not found",
        )

    await _cache.delete(entity_cache_key("locations", org_id))
    await _cache.delete(entity_cache_key("locations", org_id, entity_id=str(location_id)))
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="location_deleted",
        data={"location_id": str(location_id)},
        entity_type="location",
        entity_id=str(location_id),
    )
    log_audit(user, f"/locations/{location_id}", "delete", "location", str(location_id))


@router.get("/{location_id}/users", response_model=list[dict])
async def list_location_users(
    location_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("user:list")),
):
    """List users assigned to a location (owner/admin only)."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    if user.role not in {"owner", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners/admins can list location users",
        )

    org_id = str(user.organization_id)
    async with get_user_scoped_client(user.access_token) as client:
        assignments = await client.select(
            "user_location_access",
            filters={"location_id": str(location_id)},
        )
        if not assignments:
            return []

        user_ids = [str(a["user_id"]) for a in assignments]
        profiles = await client.select(
            "profiles",
            filters={"id": user_ids, "organization_id": org_id},
            select="id,full_name,email,role,avatar_url",
        )
        return profiles


@router.post("/{location_id}/users/{user_id}", status_code=status.HTTP_201_CREATED)
async def assign_user_to_location(
    location_id: UUID,
    user_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("user:location:assign")),
):
    """Assign a user to a location (owner/admin only)."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    if user.role not in {"owner", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners/admins can assign location access",
        )

    org_id = str(user.organization_id)
    async with get_user_scoped_client(user.access_token) as client:
        locations = await client.select(
            "locations",
            filters={"location_id": str(location_id), "organization_id": org_id},
            limit=1,
        )
        if not locations:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Location not found",
            )

        profiles = await client.select(
            "profiles",
            filters={"id": str(user_id), "organization_id": org_id},
            limit=1,
        )
        if not profiles:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found in organization",
            )

        target_role = profiles[0].get("role")
        can_manage = target_role == "manager"
        if can_manage:
            await client.delete(
                "user_location_access",
                filters={"user_id": str(user_id)},
            )

        await client.upsert(
            "user_location_access",
            {
                "user_id": str(user_id),
                "location_id": str(location_id),
                "can_manage": can_manage,
                "granted_by": user.user_id,
            },
        )

    log_audit(
        user,
        f"/locations/{location_id}/users/{user_id}",
        "create",
        "user_location_access",
        str(user_id),
    )
    return {"message": "User assigned to location"}


@router.delete("/{location_id}/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_user_from_location(
    location_id: UUID,
    user_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("user:location:assign")),
):
    """Remove a user from a location (owner/admin only)."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    if user.role not in {"owner", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owners/admins can remove location access",
        )

    async with get_user_scoped_client(user.access_token) as client:
        deleted = await client.delete(
            "user_location_access",
            filters={"user_id": str(user_id), "location_id": str(location_id)},
        )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Location assignment not found",
        )

    log_audit(
        user,
        f"/locations/{location_id}/users/{user_id}",
        "delete",
        "user_location_access",
        str(user_id),
    )

