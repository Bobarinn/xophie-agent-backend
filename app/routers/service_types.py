"""Service type routes with caching and real-time updates."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status, Query
from uuid import UUID
from typing import List, Optional

from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.location_access import build_location_filters, ensure_location_access
from app.auth.api_key import verify_agent_api_key
from app.schemas.service_type import (
    ServiceType,
    ServiceTypeCreate,
    ServiceTypeUpdate,
    ServiceTypeSummary,
    ServiceTypeForAgent,
)
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit
from app.utils.websocket_manager import manager as ws_manager
from app.utils.cache import _cache, entity_cache_key, CACHE_TTL

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/service-types", tags=["service-types"])

# Cache TTL: 5 minutes (service types don't change often)
SERVICE_TYPES_CACHE_TTL = 300


async def invalidate_service_types_cache(
    organization_id: str,
    service_type_id: Optional[str] = None,
    location_id: Optional[str] = None,
):
    """Invalidate service types cache for an organization (optionally scoped by location)."""
    # Invalidate list cache
    list_key = entity_cache_key("service_types", organization_id, suffix="list")
    await _cache.delete(list_key)
    
    # Invalidate summary cache
    summary_key = entity_cache_key("service_types", organization_id, suffix="summary")
    await _cache.delete(summary_key)
    
    # Invalidate agent cache
    if location_id:
        agent_key = entity_cache_key("service_types", organization_id, suffix=f"agent:{location_id}")
        await _cache.delete(agent_key)
    else:
        agent_key = entity_cache_key("service_types", organization_id, suffix="agent")
        await _cache.delete(agent_key)
    
    # Invalidate specific item cache
    if service_type_id:
        item_key = entity_cache_key("service_types", organization_id, suffix=service_type_id)
        await _cache.delete(item_key)
    
    logger.debug(f"Invalidated service types cache for org {organization_id}")


# =============================================================================
# AGENT ENDPOINT - For LiveKit agent to get service types
# =============================================================================

@router.get(
    "/agent",
    response_model=List[ServiceTypeForAgent],
    dependencies=[Depends(verify_agent_api_key)],
    tags=["agent"],
)
async def list_service_types_for_agent(
    organization_id: UUID = Query(..., description="Organization ID"),
    location_id: UUID = Query(..., description="Location ID"),
    include_inactive: bool = Query(False, description="Include inactive service types"),
):
    """
    List service types for the AI agent.
    
    Returns service types with fields optimized for agent decision-making:
    - name and description for understanding what the service is
    - duration_minutes for scheduling
    - requires_consultation, min_notice_hours for booking rules
    - preparation_instructions for patient communication
    - follow_up_days for recommending follow-ups
    
    **Authentication**: Requires AGENT_API_KEY header.
    """
    org_id = str(organization_id)
    location_id_str = str(location_id)
    cache_key = entity_cache_key("service_types", org_id, suffix=f"agent:{location_id_str}")
    
    # Check cache (only for active services without flag)
    if not include_inactive:
        cached = await _cache.get(cache_key)
        if cached is not None:
            return cached
    
    async with get_admin_scoped_client() as client:
        filters = {"organization_id": org_id, "location_id": location_id_str}
        if not include_inactive:
            filters["is_active"] = True
        
        service_types = await client.select(
            "service_types",
            filters=filters,
            order="display_order.asc,name.asc",
        )
    
    result = [ServiceTypeForAgent(**st) for st in service_types]
    
    # Cache active services
    if not include_inactive:
        await _cache.set(cache_key, result, SERVICE_TYPES_CACHE_TTL)
    
    return result


# =============================================================================
# USER ENDPOINTS
# =============================================================================

@router.get("", response_model=List[ServiceType])
async def list_service_types(
    include_inactive: bool = Query(False, description="Include inactive service types"),
    location_id: Optional[UUID] = Query(None, description="Filter by location ID"),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("service_type:read")),
):
    """
    List service types for the current organization.
    
    By default, only returns active service types.
    Use include_inactive=true to see all.
    
    Response is cached for 5 minutes. Cache is invalidated on create/update/delete.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    
    # Only cache active list
    if not include_inactive:
        cache_key = entity_cache_key(
            "service_types",
            org_id,
            suffix="list",
            location_id=str(location_id) if location_id else None,
        )
        cached = await _cache.get(cache_key)
        if cached is not None:
            logger.debug(f"Cache hit: service types list for org {org_id}")
            return cached

    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(
            user,
            client,
            str(location_id) if location_id else None,
        )
        filters = {"organization_id": user.organization_id, **location_filters}
        if not include_inactive:
            filters["is_active"] = True
        
        service_types = await client.select(
            "service_types",
            filters=filters,
            order="display_order.asc,name.asc",
        )

    result = [ServiceType(**st) for st in service_types]
    
    # Cache active list
    if not include_inactive:
        await _cache.set(cache_key, result, SERVICE_TYPES_CACHE_TTL)
    
    return result


@router.get("/summary", response_model=List[ServiceTypeSummary])
async def list_service_types_summary(
    location_id: Optional[UUID] = Query(None, description="Filter by location ID"),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("service_type:read")),
):
    """
    Get a simplified list of service types for dropdowns/selects.
    
    Only returns active service types with minimal fields.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    cache_key = entity_cache_key(
        "service_types",
        org_id,
        suffix="summary",
        location_id=str(location_id) if location_id else None,
    )
    
    cached = await _cache.get(cache_key)
    if cached is not None:
        return cached

    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(
            user,
            client,
            str(location_id) if location_id else None,
        )
        filters = {"organization_id": user.organization_id, "is_active": True, **location_filters}
        service_types = await client.select(
            "service_types",
            filters=filters,
            select="service_type_id,name,duration_minutes,color,is_active,location_id",
            order="display_order.asc,name.asc",
        )

    result = [ServiceTypeSummary(**st) for st in service_types]
    await _cache.set(cache_key, result, SERVICE_TYPES_CACHE_TTL)
    
    return result


@router.get("/{service_type_id}", response_model=ServiceType)
async def get_service_type(
    service_type_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("service_type:read")),
):
    """Get a specific service type by ID."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    cache_key = entity_cache_key("service_types", org_id, suffix=str(service_type_id))
    
    cached = await _cache.get(cache_key)
    if cached is not None:
        return cached

    async with get_user_scoped_client(user.access_token) as client:
        service_types = await client.select(
            "service_types",
            filters={
                "service_type_id": str(service_type_id),
                "organization_id": user.organization_id,
            },
        )

    if not service_types:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service type not found",
        )

    result = ServiceType(**service_types[0])
    await _cache.set(cache_key, result, SERVICE_TYPES_CACHE_TTL)
    
    return result


@router.post("", response_model=ServiceType, status_code=status.HTTP_201_CREATED)
async def create_service_type(
    data: ServiceTypeCreate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("service_type:write")),
):
    """
    Create a new service type.
    
    Requires owner or receptionist role.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        await ensure_location_access(user, client, str(data.location_id))
        # Check for duplicate name
        existing = await client.select(
            "service_types",
            filters={
                "organization_id": user.organization_id,
                "location_id": str(data.location_id),
                "name": data.name,
            },
        )
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Service type '{data.name}' already exists",
            )
        
        # Create service type
        service_types = await client.insert(
            "service_types",
            {
                "organization_id": user.organization_id,
                **data.model_dump(exclude_none=True),
            },
        )

    if not service_types:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create service type",
        )

    service_type_id = service_types[0]["service_type_id"]
    org_id = str(user.organization_id)
    
    log_audit(user, "/service-types", "create", "service_type", str(service_type_id))

    # Invalidate cache
    await invalidate_service_types_cache(org_id, location_id=str(service_types[0].get("location_id")))

    # Broadcast WebSocket event
    st_data = service_types[0]
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="service_type_created",
        data={
            "service_type_id": str(st_data["service_type_id"]),
            "name": st_data.get("name"),
            "duration_minutes": st_data.get("duration_minutes"),
            "color": st_data.get("color"),
            "location_id": str(st_data.get("location_id")),
        },
        entity_type="service_type",
        entity_id=str(service_type_id),
        location_id=str(st_data.get("location_id")),
        broadcast_scope="location",
    )

    return ServiceType(**service_types[0])


@router.patch("/{service_type_id}", response_model=ServiceType)
async def update_service_type(
    service_type_id: UUID,
    data: ServiceTypeUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("service_type:write")),
):
    """
    Update a service type.
    
    Requires owner or receptionist role.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    update_data = data.model_dump(exclude_unset=True)
    
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update",
        )

    async with get_user_scoped_client(user.access_token) as client:
        if "location_id" in update_data and update_data["location_id"]:
            await ensure_location_access(user, client, str(update_data["location_id"]))
        # Check if name is being changed and would conflict
        if "name" in update_data:
            existing = await client.select(
                "service_types",
                filters={
                    "organization_id": user.organization_id,
                    "name": update_data["name"],
                },
            )
            if existing and str(existing[0]["service_type_id"]) != str(service_type_id):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Service type '{update_data['name']}' already exists",
                )
        
        service_types = await client.update(
            "service_types",
            {
                "service_type_id": str(service_type_id),
                "organization_id": user.organization_id,
            },
            update_data,
        )

    if not service_types:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service type not found",
        )

    org_id = str(user.organization_id)
    
    log_audit(
        user,
        f"/service-types/{service_type_id}",
        "update",
        "service_type",
        str(service_type_id),
        {"updated_fields": list(update_data.keys())},
    )

    # Invalidate cache
    await invalidate_service_types_cache(
        org_id,
        str(service_type_id),
        location_id=str(service_types[0].get("location_id")),
    )

    # Broadcast WebSocket event
    st_data = service_types[0]
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="service_type_updated",
        data={
            "service_type_id": str(st_data["service_type_id"]),
            "name": st_data.get("name"),
            "duration_minutes": st_data.get("duration_minutes"),
            "color": st_data.get("color"),
            "is_active": st_data.get("is_active"),
            "changes": list(update_data.keys()),
            "location_id": str(st_data.get("location_id")),
        },
        entity_type="service_type",
        entity_id=str(service_type_id),
        location_id=str(st_data.get("location_id")),
        broadcast_scope="location",
    )

    return ServiceType(**service_types[0])


@router.delete("/{service_type_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service_type(
    service_type_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("service_type:delete")),
):
    """
    Delete a service type.
    
    Requires owner role.
    
    Note: Consider using PATCH to set is_active=false instead of deleting.
    This preserves historical data integrity.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        # Check if service type exists
        existing = await client.select(
            "service_types",
            filters={
                "service_type_id": str(service_type_id),
                "organization_id": user.organization_id,
            },
        )

        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service type not found",
            )

        # Delete service type
        await client.delete(
            "service_types",
            {
                "service_type_id": str(service_type_id),
                "organization_id": user.organization_id,
            },
        )

    org_id = str(user.organization_id)
    
    log_audit(user, f"/service-types/{service_type_id}", "delete", "service_type", str(service_type_id))

    # Invalidate cache
    await invalidate_service_types_cache(
        org_id,
        str(service_type_id),
        location_id=str(existing[0].get("location_id")),
    )

    # Broadcast WebSocket event
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="service_type_deleted",
        data={"service_type_id": str(service_type_id)},
        entity_type="service_type",
        entity_id=str(service_type_id),
    )

    return None


@router.post("/reorder", status_code=status.HTTP_200_OK)
async def reorder_service_types(
    order: List[UUID],
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("service_type:write")),
):
    """
    Reorder service types by providing an ordered list of IDs.
    
    The display_order will be set based on the position in the list.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    if not order:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Order list cannot be empty",
        )

    location_ids: set[str] = set()
    async with get_user_scoped_client(user.access_token) as client:
        # Fetch location_ids for invalidation
        existing = await client.select(
            "service_types",
            filters={"service_type_id": [str(id) for id in order]},
            select="service_type_id,location_id",
        )
        location_ids = {str(st.get("location_id")) for st in existing if st.get("location_id")}

        # Update display_order for each service type
        for index, service_type_id in enumerate(order):
            await client.update(
                "service_types",
                {
                    "service_type_id": str(service_type_id),
                    "organization_id": user.organization_id,
                },
                {"display_order": index},
            )

    org_id = str(user.organization_id)
    
    log_audit(user, "/service-types/reorder", "reorder", "service_type", None, {"order": [str(id) for id in order]})

    # Invalidate cache (per location)
    if location_ids:
        for loc_id in location_ids:
            await invalidate_service_types_cache(org_id, location_id=loc_id)
    else:
        await invalidate_service_types_cache(org_id)

    # Broadcast WebSocket event
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="service_types_reordered",
        data={"order": [str(id) for id in order]},
        entity_type="service_type",
        entity_id=None,
    )

    return {"message": "Service types reordered successfully", "order": [str(id) for id in order]}



