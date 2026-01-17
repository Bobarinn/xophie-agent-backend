"""Location routes."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID
from typing import List
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.schemas.location import Location, LocationCreate, LocationUpdate
from app.supabase.client import get_user_scoped_client
from app.utils.cache import _cache, entity_cache_key, CACHE_TTL
from app.utils.logging import log_audit
from app.utils.websocket_manager import manager as ws_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/locations", tags=["locations"])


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

    await _cache.delete(entity_cache_key("locations", org_id))
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="location_created",
        data={"location_id": location["location_id"]},
        entity_type="location",
        entity_id=str(location["location_id"]),
    )
    log_audit(user, "/locations", "create", "location", str(location["location_id"]))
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

