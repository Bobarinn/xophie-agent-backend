"""Appointment routes with caching and real-time updates."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID
from datetime import date, time, timedelta
from typing import Dict, Optional
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.schemas.appointment import Appointment, AppointmentCreate, AppointmentUpdate, AppointmentServiceType
from app.supabase.client import get_user_scoped_client
from app.utils.logging import log_audit
from app.utils.websocket_manager import manager as ws_manager
from app.utils.cache import (
    invalidate_appointments_cache,
    invalidate_analytics_cache,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/appointments", tags=["appointments"])

# Default appointment duration in minutes (fallback if service type not found)
DEFAULT_APPOINTMENT_DURATION_MINUTES = 30


# =============================================================================
# HELPER FUNCTIONS FOR SERVICE TYPES
# =============================================================================

async def _fetch_service_types_map(client, org_id: str) -> Dict[str, dict]:
    """Fetch all service types for an organization and return as a map."""
    service_types = await client.select(
        "service_types",
        filters={"organization_id": org_id},
    )
    return {str(st["service_type_id"]): st for st in service_types}


async def _validate_service_type_id(client, org_id: str, service_type_id: UUID) -> dict:
    """
    Validate that service_type_id exists and belongs to the organization.
    Returns the service type data if valid.
    """
    service_types = await client.select(
        "service_types",
        filters={
            "service_type_id": str(service_type_id),
            "organization_id": org_id,
        },
        limit=1,
    )
    
    if not service_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid service_type_id: {service_type_id}. Must be a valid service type for this organization.",
        )
    
    if not service_types[0].get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Service type '{service_types[0]['name']}' is not active.",
        )
    
    return service_types[0]


def _enrich_appointment_with_service_type(
    appointment_data: dict,
    service_types_map: Dict[str, dict],
) -> Appointment:
    """
    Enrich appointment data with expanded service type information.
    """
    service_type_id = appointment_data.get("service_type_id")
    expanded_service_type = None
    
    if service_type_id:
        st_id_str = str(service_type_id)
        if st_id_str in service_types_map:
            st = service_types_map[st_id_str]
            expanded_service_type = AppointmentServiceType(
                service_type_id=st["service_type_id"],
                name=st["name"],
                duration_minutes=st["duration_minutes"],
                color=st.get("color"),
                preparation_instructions=st.get("preparation_instructions"),
            )
    
    return Appointment(
        appointment_id=appointment_data["appointment_id"],
        organization_id=appointment_data["organization_id"],
        patient_id=appointment_data["patient_id"],
        provider_id=appointment_data["provider_id"],
        appointment_date=appointment_data["appointment_date"],
        appointment_time=appointment_data["appointment_time"],
        service_type_id=UUID(str(service_type_id)) if service_type_id else None,
        service_type=expanded_service_type,
        service_type_legacy=appointment_data.get("service_type_legacy"),
        agent_id=appointment_data.get("agent_id"),
        status=appointment_data.get("status", "scheduled"),
        created_at=appointment_data["created_at"],
    )


def _get_duration_minutes(service_type_data: Optional[dict]) -> int:
    """Get duration from service type or return default."""
    if service_type_data:
        return service_type_data.get("duration_minutes", DEFAULT_APPOINTMENT_DURATION_MINUTES)
    return DEFAULT_APPOINTMENT_DURATION_MINUTES


@router.get("", response_model=list[Appointment])
async def list_appointments(
    appointment_date: date | None = None,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:read")),
):
    """
    List appointments for the current organization, optionally filtered by date.
    
    Response includes expanded service_type with name, duration, color, and instructions.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)

    async with get_user_scoped_client(user.access_token) as client:
        filters = {"organization_id": user.organization_id}
        if appointment_date:
            filters["appointment_date"] = appointment_date.isoformat()

        appointments = await client.select(
            "appointments",
            filters=filters,
            order="appointment_date.asc,appointment_time.asc",
        )
        
        # Fetch service types for enrichment
        service_types_map = await _fetch_service_types_map(client, org_id)

    # Enrich appointments with service type details
    return [
        _enrich_appointment_with_service_type(apt, service_types_map)
        for apt in appointments
    ]


@router.get("/{appointment_id}", response_model=Appointment)
async def get_appointment(
    appointment_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:read")),
):
    """Get a specific appointment with expanded service type details."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)

    async with get_user_scoped_client(user.access_token) as client:
        appointments = await client.select(
            "appointments",
            filters={
                "appointment_id": str(appointment_id),
                "organization_id": user.organization_id,
            },
        )

        if not appointments:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found"
            )

        # Fetch service types for enrichment
        service_types_map = await _fetch_service_types_map(client, org_id)

    return _enrich_appointment_with_service_type(appointments[0], service_types_map)


@router.post("", response_model=Appointment, status_code=status.HTTP_201_CREATED)
async def create_appointment(
    data: AppointmentCreate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:write")),
):
    """
    Create a new appointment.

    service_type_id must be a valid UUID from the service_types table.
    Uses the service type's duration_minutes to calculate appointment end time.
    Enforces conflict check; returns 409 on unique violation.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)

    async with get_user_scoped_client(user.access_token) as client:
        # Validate service_type_id and get service type data
        service_type_data = await _validate_service_type_id(client, org_id, data.service_type_id)
        duration_minutes = _get_duration_minutes(service_type_data)
        
        # Check for conflicts (same provider, date, time)
        conflicts = await client.select(
            "appointments",
            filters={
                "provider_id": str(data.provider_id),
                "appointment_date": data.appointment_date.isoformat(),
                "appointment_time": data.appointment_time.isoformat(),
                "status": "scheduled",  # Only check scheduled appointments
            },
        )

        if conflicts:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Appointment slot already booked",
            )

        # Create appointment
        insert_data = {
            "organization_id": user.organization_id,
            "patient_id": str(data.patient_id),
            "provider_id": str(data.provider_id),
            "appointment_date": data.appointment_date.isoformat(),
            "appointment_time": data.appointment_time.isoformat(),
            "service_type_id": str(data.service_type_id),
            "agent_id": data.agent_id,
        }
        
        appointments = await client.insert("appointments", insert_data)

        if not appointments:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create appointment",
            )

        appointment_id = appointments[0]["appointment_id"]
        apt_data = appointments[0]
        
        # Create corresponding schedule block for the appointment
        try:
            # Calculate end time using service type duration
            appointment_time_obj = (
                time.fromisoformat(apt_data["appointment_time"])
                if isinstance(apt_data["appointment_time"], str)
                else apt_data["appointment_time"]
            )
            
            # Convert time to datetime for calculation
            appointment_datetime = timedelta(
                hours=appointment_time_obj.hour,
                minutes=appointment_time_obj.minute,
                seconds=appointment_time_obj.second
            )
            end_datetime = appointment_datetime + timedelta(minutes=duration_minutes)
            
            # Convert back to time
            total_seconds = int(end_datetime.total_seconds())
            end_hour = total_seconds // 3600
            end_minute = (total_seconds % 3600) // 60
            end_second = total_seconds % 60
            end_time_obj = time(hour=end_hour, minute=end_minute, second=end_second)
            
            # Create schedule block with service type name
            schedule_block_data = {
                "provider_id": str(data.provider_id),
                "organization_id": user.organization_id,
                "schedule_date": data.appointment_date.isoformat(),
                "start_time": appointment_time_obj.isoformat(),
                "end_time": end_time_obj.isoformat(),
                "is_blocked": True,
                "reason": f"Appointment: {service_type_data['name']}",
            }
            
            await client.insert("provider_schedules", schedule_block_data)
        except Exception as e:
            # Log error but don't fail appointment creation
            logger.warning(f"Failed to create schedule block for appointment {appointment_id}: {e}")
        
        # Fetch service types map for response enrichment
        service_types_map = {str(service_type_data["service_type_id"]): service_type_data}
    
    log_audit(user, "/appointments", "create", "appointment", str(appointment_id))

    # Invalidate caches (appointments + analytics since count changed)
    await invalidate_appointments_cache(org_id)
    await invalidate_analytics_cache(org_id)

    # Enrich appointment for response
    result = _enrich_appointment_with_service_type(apt_data, service_types_map)

    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="appointment_created",
        data={
            "appointment_id": str(apt_data["appointment_id"]),
            "patient_id": str(apt_data.get("patient_id", "")),
            "provider_id": str(apt_data.get("provider_id", "")),
            "agent_id": apt_data.get("agent_id"),
            "appointment_date": apt_data.get("appointment_date"),
            "appointment_time": str(apt_data.get("appointment_time", "")),
            "service_type_id": str(data.service_type_id),
            "service_type_name": service_type_data["name"],
            "status": apt_data.get("status", "scheduled"),
        },
        entity_type="appointment",
        entity_id=str(appointment_id),
    )

    return result


@router.patch("/{appointment_id}", response_model=Appointment)
async def update_appointment(
    appointment_id: UUID,
    data: AppointmentUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:write")),
):
    """
    Update an appointment.
    
    service_type_id must be a valid UUID from the service_types table.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    update_data = data.model_dump(exclude_unset=True)
    
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update",
        )
    
    # Convert service_type_id UUID to string for DB
    if "service_type_id" in update_data and update_data["service_type_id"]:
        update_data["service_type_id"] = str(update_data["service_type_id"])

    service_type_data = None
    
    async with get_user_scoped_client(user.access_token) as client:
        # Validate service_type_id if being updated
        if "service_type_id" in update_data and update_data["service_type_id"]:
            service_type_data = await _validate_service_type_id(
                client, org_id, UUID(update_data["service_type_id"])
            )
        
        # Get current appointment
        current = await client.select(
            "appointments",
            filters={
                "appointment_id": str(appointment_id),
                "organization_id": user.organization_id,
            },
        )
        if not current:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )

        # If updating date/time/provider, check for conflicts
        if any(key in update_data for key in ["appointment_date", "appointment_time", "provider_id"]):
            # Merge with updates
            provider_id = update_data.get("provider_id", current[0]["provider_id"])
            appointment_date = update_data.get(
                "appointment_date", current[0]["appointment_date"]
            )
            appointment_time = update_data.get(
                "appointment_time", current[0]["appointment_time"]
            )

            # Check conflicts (excluding current appointment)
            conflicts = await client.select(
                "appointments",
                filters={
                    "provider_id": str(provider_id),
                    "appointment_date": (
                        appointment_date.isoformat()
                        if isinstance(appointment_date, date)
                        else appointment_date
                    ),
                    "appointment_time": (
                        appointment_time.isoformat()
                        if hasattr(appointment_time, "isoformat")
                        else appointment_time
                    ),
                    "status": "scheduled",
                },
            )

            # Filter out current appointment
            conflicts = [
                c
                for c in conflicts
                if c["appointment_id"] != str(appointment_id)
            ]

            if conflicts:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Appointment slot already booked",
                )
            
            # Update schedule block if date/time/provider changed
            # Find and delete old schedule block
            old_provider_id = current[0]["provider_id"]
            old_date = current[0]["appointment_date"]
            old_time = current[0]["appointment_time"]
            
            # Find schedule blocks matching the old appointment
            old_blocks = await client.select(
                "provider_schedules",
                filters={
                    "provider_id": str(old_provider_id),
                    "schedule_date": (
                        old_date.isoformat() if isinstance(old_date, date) else old_date
                    ),
                    "start_time": (
                        old_time.isoformat() if hasattr(old_time, "isoformat") else str(old_time)
                    ),
                    "is_blocked": True,
                },
            )
            
            # Delete old schedule blocks
            for block in old_blocks:
                reason = block.get("reason", "")
                if "Appointment:" in reason:
                    await client.delete(
                        "provider_schedules",
                        {"schedule_id": block["schedule_id"]},
                    )
            
            # Get service type for duration calculation
            current_service_type_id = update_data.get("service_type_id") or current[0].get("service_type_id")
            if current_service_type_id and not service_type_data:
                try:
                    service_type_data = await _validate_service_type_id(
                        client, org_id, UUID(str(current_service_type_id))
                    )
                except HTTPException:
                    service_type_data = None
            
            duration_minutes = _get_duration_minutes(service_type_data)
            
            # Create new schedule block for updated appointment time
            new_provider_id = str(provider_id)
            new_date = (
                appointment_date.isoformat()
                if isinstance(appointment_date, date)
                else appointment_date
            )
            new_time = (
                appointment_time.isoformat()
                if hasattr(appointment_time, "isoformat")
                else appointment_time
            )
            
            # Parse time and calculate end time
            if isinstance(new_time, str):
                new_time_obj = time.fromisoformat(new_time)
            else:
                new_time_obj = new_time
            
            appointment_datetime = timedelta(
                hours=new_time_obj.hour,
                minutes=new_time_obj.minute,
                seconds=new_time_obj.second
            )
            end_datetime = appointment_datetime + timedelta(minutes=duration_minutes)
            
            total_seconds = int(end_datetime.total_seconds())
            end_hour = total_seconds // 3600
            end_minute = (total_seconds % 3600) // 60
            end_second = total_seconds % 60
            end_time_obj = time(hour=end_hour, minute=end_minute, second=end_second)
            
            # Get service type name for reason
            service_type_name = service_type_data["name"] if service_type_data else "general"
            
            # Create new schedule block
            schedule_block_data = {
                "provider_id": new_provider_id,
                "organization_id": user.organization_id,
                "schedule_date": new_date,
                "start_time": new_time_obj.isoformat(),
                "end_time": end_time_obj.isoformat(),
                "is_blocked": True,
                "reason": f"Appointment: {service_type_name}",
            }
            
            try:
                await client.insert("provider_schedules", schedule_block_data)
            except Exception as e:
                logger.warning(f"Failed to create schedule block for updated appointment {appointment_id}: {e}")

        # Update the appointment
        appointments = await client.update(
            "appointments",
            {
                "appointment_id": str(appointment_id),
                "organization_id": user.organization_id,
            },
            update_data,
        )

        if not appointments:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found"
            )

        # Fetch service types map for response enrichment
        service_types_map = await _fetch_service_types_map(client, org_id)

    log_audit(
        user,
        f"/appointments/{appointment_id}",
        "update",
        "appointment",
        str(appointment_id),
        {"updated_fields": list(update_data.keys())},
    )

    # Invalidate caches
    await invalidate_appointments_cache(org_id, str(appointment_id))
    await invalidate_analytics_cache(org_id)

    # Enrich appointment for response
    apt_data = appointments[0]
    result = _enrich_appointment_with_service_type(apt_data, service_types_map)

    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="appointment_updated",
        data={
            "appointment_id": str(apt_data["appointment_id"]),
            "patient_id": str(apt_data.get("patient_id", "")),
            "provider_id": str(apt_data.get("provider_id", "")),
            "agent_id": apt_data.get("agent_id"),
            "appointment_date": apt_data.get("appointment_date"),
            "appointment_time": str(apt_data.get("appointment_time", "")),
            "service_type_id": apt_data.get("service_type_id"),
            "service_type_name": result.service_type.name if result.service_type else None,
            "status": apt_data.get("status", "scheduled"),
            "changes": list(update_data.keys()),
        },
        entity_type="appointment",
        entity_id=str(appointment_id),
    )

    return result


@router.post("/{appointment_id}/cancel", response_model=Appointment)
async def cancel_appointment(
    appointment_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:cancel")),
):
    """Cancel an appointment and free up the schedule block."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)

    async with get_user_scoped_client(user.access_token) as client:
        # Get appointment details before updating
        current_appointments = await client.select(
            "appointments",
            filters={
                "appointment_id": str(appointment_id),
                "organization_id": user.organization_id,
            },
        )
        
        if not current_appointments:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found"
            )
        
        current_apt = current_appointments[0]
        
        # Delete corresponding schedule block
        try:
            provider_id = current_apt["provider_id"]
            apt_date = current_apt["appointment_date"]
            apt_time = current_apt["appointment_time"]
            
            # Find schedule blocks matching the appointment
            schedule_blocks = await client.select(
                "provider_schedules",
                filters={
                    "provider_id": str(provider_id),
                    "schedule_date": (
                        apt_date.isoformat() if isinstance(apt_date, date) else apt_date
                    ),
                    "start_time": (
                        apt_time.isoformat() if hasattr(apt_time, "isoformat") else str(apt_time)
                    ),
                    "is_blocked": True,
                },
            )
            
            # Delete matching schedule blocks
            for block in schedule_blocks:
                reason = block.get("reason", "")
                if "Appointment:" in reason:
                    await client.delete(
                        "provider_schedules",
                        {"schedule_id": block["schedule_id"]},
                    )
        except Exception as e:
            logger.warning(f"Failed to delete schedule block for appointment {appointment_id}: {e}")
        
        # Update appointment status
        appointments = await client.update(
            "appointments",
            {
                "appointment_id": str(appointment_id),
                "organization_id": user.organization_id,
            },
            {"status": "cancelled"},
        )

        if not appointments:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found"
            )

        # Fetch service types map for response enrichment
        service_types_map = await _fetch_service_types_map(client, org_id)

    log_audit(
        user,
        f"/appointments/{appointment_id}/cancel",
        "update",
        "appointment",
        str(appointment_id),
        {"action": "cancel"},
    )

    # Invalidate caches
    await invalidate_appointments_cache(org_id, str(appointment_id))
    await invalidate_analytics_cache(org_id)

    # Enrich appointment for response
    apt_data = appointments[0]
    result = _enrich_appointment_with_service_type(apt_data, service_types_map)

    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="appointment_cancelled",
        data={
            "appointment_id": str(apt_data["appointment_id"]),
            "patient_id": str(apt_data.get("patient_id", "")),
            "provider_id": str(apt_data.get("provider_id", "")),
            "appointment_date": apt_data.get("appointment_date"),
            "appointment_time": str(apt_data.get("appointment_time", "")),
            "service_type_id": apt_data.get("service_type_id"),
            "service_type_name": result.service_type.name if result.service_type else None,
            "status": "cancelled",
        },
        entity_type="appointment",
        entity_id=str(appointment_id),
    )

    return result

