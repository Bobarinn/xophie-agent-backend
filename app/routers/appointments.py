"""Appointment routes with caching and real-time updates."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status, Header
from uuid import UUID
from datetime import date, time, timedelta
from typing import Dict, Optional, Any
from pydantic import BaseModel, Field
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.location_access import build_location_filters, ensure_location_access
from app.auth.api_key import verify_agent_api_key
from app.utils.idempotency import (
    check_idempotency_key,
    store_idempotency_key,
)
from app.schemas.appointment import (
    Appointment,
    AppointmentCreate,
    AppointmentUpdate,
    AppointmentServiceType,
    AppointmentDetail,
    AppointmentPatient,
    AppointmentCallSummary,
)
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit, audit_logger
from app.utils.websocket_manager import manager as ws_manager
from app.utils.notifications import trigger_appointment_notifications_background
from app.utils.cache import (
    _cache,
    entity_cache_key,
    invalidate_appointments_cache,
    invalidate_analytics_cache,
    CACHE_TTL,
)
import json
from datetime import datetime as dt

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/appointments", tags=["appointments"])

# Default appointment duration in minutes (fallback if service type not found)
DEFAULT_APPOINTMENT_DURATION_MINUTES = 30


# =============================================================================
# HELPER FUNCTIONS FOR SERVICE TYPES
# =============================================================================

async def _fetch_service_types_map(
    client,
    org_id: str,
    location_id: Optional[str] = None,
) -> Dict[str, dict]:
    """Fetch all service types for an organization (optionally scoped by location) and return as a map."""
    filters = {"organization_id": org_id}
    if location_id:
        filters["location_id"] = location_id
    service_types = await client.select(
        "service_types",
        filters=filters,
    )
    return {str(st["service_type_id"]): st for st in service_types}


async def _validate_service_type_id(
    client,
    org_id: str,
    service_type_id: UUID,
    location_id: Optional[str] = None,
) -> dict:
    """
    Validate that service_type_id exists and belongs to the organization.
    Returns the service type data if valid.
    """
    filters = {
        "service_type_id": str(service_type_id),
        "organization_id": org_id,
    }
    if location_id:
        filters["location_id"] = location_id
    service_types = await client.select(
        "service_types",
        filters=filters,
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
        location_id=UUID(str(appointment_data["location_id"])) if appointment_data.get("location_id") is not None else None,
        status=appointment_data.get("status", "scheduled"),
        created_at=appointment_data["created_at"],
    )


def _get_duration_minutes(service_type_data: Optional[dict]) -> int:
    """Get duration from service type or return default."""
    if service_type_data:
        return service_type_data.get("duration_minutes", DEFAULT_APPOINTMENT_DURATION_MINUTES)
    return DEFAULT_APPOINTMENT_DURATION_MINUTES


# =============================================================================
# AGENT SCHEMAS
# =============================================================================

class AppointmentCreateFromAgent(BaseModel):
    """
    Schema for agent-initiated appointment creation.
    
    Includes organization_id since agent requests don't have user context.
    """
    organization_id: str = Field(description="Organization UUID")
    location_id: UUID = Field(description="Location UUID")
    patient_id: UUID = Field(description="Patient UUID")
    provider_id: UUID = Field(description="Provider UUID")
    appointment_date: date = Field(description="Appointment date (YYYY-MM-DD)")
    appointment_time: time = Field(description="Appointment time (HH:MM:SS)")
    service_type_id: UUID = Field(description="Service type UUID")
    agent_id: Optional[str] = Field(default=None, description="Agent ID that booked this")
    call_id: Optional[UUID] = Field(default=None, description="Call ID to link appointment to call")
    send_sms: bool = Field(default=True, description="Send SMS confirmation to patient")
    send_email: bool = Field(default=True, description="Send email confirmation to patient")


class AppointmentCreateResponse(BaseModel):
    """Response for appointment creation with notification status."""
    appointment: Appointment
    notifications: Dict[str, Any] = Field(
        default_factory=dict,
        description="Status of SMS/email notifications",
    )


class AppointmentLookupRequest(BaseModel):
    """Request for looking up patient appointments."""
    organization_id: str = Field(description="Organization UUID")
    location_id: UUID = Field(description="Location UUID")
    patient_id: Optional[UUID] = Field(default=None, description="Patient ID if known")
    phone: Optional[str] = Field(default=None, description="Phone to find patient")
    name: Optional[str] = Field(default=None, description="Name to find patient")
    include_past: bool = Field(default=False, description="Include past appointments")
    limit: int = Field(default=10, ge=1, le=50, description="Max appointments to return")


class AppointmentLookupItem(BaseModel):
    """Single appointment in lookup response."""
    appointment_id: UUID
    appointment_date: date
    appointment_time: time
    service_type: Optional[str] = None
    provider_name: Optional[str] = None
    status: str


class AppointmentLookupResponse(BaseModel):
    """Response for appointment lookup."""
    patient_id: Optional[UUID] = None
    patient_name: Optional[str] = None
    appointments: list[AppointmentLookupItem]
    total_count: int


class AppointmentCancelRequest(BaseModel):
    """Request to cancel an appointment."""
    organization_id: str = Field(description="Organization UUID")
    location_id: UUID = Field(description="Location UUID")
    appointment_id: UUID = Field(description="Appointment to cancel")
    patient_id: Optional[UUID] = Field(default=None, description="For verification")
    phone: Optional[str] = Field(default=None, description="For verification")
    name: Optional[str] = Field(default=None, description="For verification")
    reason: Optional[str] = Field(default=None, max_length=500, description="Cancellation reason")


class AppointmentCancelResponse(BaseModel):
    """Response for appointment cancellation."""
    success: bool
    appointment_id: Optional[UUID] = None
    cancelled_date: Optional[date] = None
    cancelled_time: Optional[time] = None
    service_type: Optional[str] = None
    message: str
    error: Optional[str] = None


@router.get("", response_model=list[Appointment])
async def list_appointments(
    appointment_date: date | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    status_filter: str | None = None,
    provider_id: UUID | None = None,
    patient_id: UUID | None = None,
    service_type_id: UUID | None = None,
    patient_search: str | None = None,
    location_id: UUID | None = None,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:read")),
):
    """
    List appointments for the current organization with flexible filtering.
    
    **Filter Options:**
    - `appointment_date`: Exact date filter (YYYY-MM-DD)
    - `start_date` + `end_date`: Date range filter (inclusive)
    - `status_filter`: Filter by status (scheduled, confirmed, completed, cancelled, no_show)
    - `provider_id`: Filter by provider UUID
    - `patient_id`: Filter by patient UUID
    - `service_type_id`: Filter by service type UUID
    - `patient_search`: Search by patient name, email, or phone (case-insensitive)
    
    **Notes:**
    - If `appointment_date` is provided, it takes precedence over date range
    - `patient_search` searches across patient full_name, email, and phone fields
    - Response includes expanded service_type with name, duration, color, and instructions
    
    **Caching:** Results are cached for 1 minute (non-search queries only).
    Cache is invalidated on create/update/cancel.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    location_id_str = str(location_id) if location_id else None
    
    # Build cache key based on filters
    cache_parts = ["list"]
    if appointment_date:
        cache_parts.append(f"d{appointment_date.isoformat()}")
    if start_date:
        cache_parts.append(f"sd{start_date.isoformat()}")
    if end_date:
        cache_parts.append(f"ed{end_date.isoformat()}")
    if status_filter:
        cache_parts.append(f"st{status_filter}")
    if provider_id:
        cache_parts.append(f"pv{provider_id}")
    if patient_id:
        cache_parts.append(f"pt{patient_id}")
    if service_type_id:
        cache_parts.append(f"sv{service_type_id}")
    if patient_search:
        cache_parts.append(f"ps{patient_search.lower()}")
    
    cache_key = entity_cache_key(
        "appointments",
        org_id,
        suffix=":".join(cache_parts),
        location_id=location_id_str,
    )
    
    # Try cache first (skip cache for search queries to avoid cache explosion)
    if not patient_search:
        cached_data = await _cache.get(cache_key)
        if cached_data is not None:
            logger.debug(f"Cache hit: appointments for org {org_id}")
            return cached_data

    async with get_user_scoped_client(user.access_token) as client:
        # If patient_search is provided, first find matching patient IDs
        matching_patient_ids: set[str] | None = None
        if patient_search:
            search_lower = patient_search.lower()
            patients = await client.select(
                "patients",
                filters={"organization_id": user.organization_id},
            )
            # Use `or ""` to handle None values (not just missing keys)
            matching_patient_ids = {
                str(p["patient_id"])
                for p in patients
                if search_lower in (p.get("full_name") or "").lower()
                or search_lower in (p.get("email") or "").lower()
                or search_lower in (p.get("phone") or "").lower()
            }
            
            # If no patients match, return empty list early
            if not matching_patient_ids:
                return []
        
        location_filters = await build_location_filters(
            user,
            client,
            str(location_id) if location_id else None,
        )
        filters: Dict[str, str | UUID] = {"organization_id": user.organization_id, **location_filters}
        
        # Apply exact date filter
        if appointment_date:
            filters["appointment_date"] = appointment_date.isoformat()
        
        # Apply status filter
        if status_filter:
            filters["status"] = status_filter
        
        # Apply provider filter
        if provider_id:
            filters["provider_id"] = str(provider_id)
        
        # Apply patient filter (only if not using patient_search)
        if patient_id and not patient_search:
            filters["patient_id"] = str(patient_id)
        
        # Apply service type filter
        if service_type_id:
            filters["service_type_id"] = str(service_type_id)

        appointments = await client.select(
            "appointments",
            filters=filters,
            order="appointment_date.asc,appointment_time.asc",
        )
        
        # Filter by matching patient IDs (from patient_search)
        if matching_patient_ids is not None:
            appointments = [
                apt for apt in appointments
                if str(apt.get("patient_id", "")) in matching_patient_ids
            ]
        
        # Apply date range filter in Python (PostgREST range filtering is complex)
        if not appointment_date and (start_date or end_date):
            filtered_appointments = []
            for apt in appointments:
                apt_date_str = apt.get("appointment_date")
                if apt_date_str:
                    if isinstance(apt_date_str, str):
                        apt_date = date.fromisoformat(apt_date_str)
                    else:
                        apt_date = apt_date_str
                    
                    # Check date range
                    if start_date and apt_date < start_date:
                        continue
                    if end_date and apt_date > end_date:
                        continue
                    
                    filtered_appointments.append(apt)
            appointments = filtered_appointments
        
        # Fetch service types for enrichment (with location_id if available)
        location_id_str = str(location_id) if location_id else None
        service_types_map = await _fetch_service_types_map(client, org_id, location_id=location_id_str)

    # Enrich appointments with service type details
    result = [
        _enrich_appointment_with_service_type(apt, service_types_map)
        for apt in appointments
    ]
    
    # Cache the result (skip for search queries to avoid cache explosion)
    if not patient_search:
        await _cache.set(cache_key, result, CACHE_TTL["appointments"])
    
    return result


@router.get("/{appointment_id}", response_model=AppointmentDetail)
async def get_appointment(
    appointment_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:read")),
):
    """
    Get a specific appointment with full details.
    
    Returns:
    - Core appointment data
    - Expanded service_type (name, duration, color, instructions)
    - Patient details (full_name, email, phone, date_of_birth)
    - Call details if booked by agent (call_id, summary, status, duration)
    
    This endpoint is designed for appointment detail views where all related
    information is needed in a single request.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)

    async with get_user_scoped_client(user.access_token) as client:
        # Fetch appointment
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

        apt_data = appointments[0]

        # Fetch service types for enrichment (with location_id if available)
        location_id = apt_data.get("location_id")
        location_id_str = str(location_id) if location_id else None
        service_types_map = await _fetch_service_types_map(client, org_id, location_id=location_id_str)
        
        # Fetch patient details
        patient_data = None
        patient_id = apt_data.get("patient_id")
        if patient_id:
            patients = await client.select(
                "patients",
                filters={"patient_id": str(patient_id)},
                limit=1,
            )
            if patients:
                p = patients[0]
                patient_data = AppointmentPatient(
                    patient_id=p["patient_id"],
                    full_name=p.get("full_name", "Unknown"),
                    email=p.get("email"),
                    phone=p.get("phone"),
                    date_of_birth=p.get("date_of_birth"),
                    address=p.get("address"),
                    insurance_provider=p.get("insurance_provider"),
                    insurance_id=p.get("insurance_id"),
                    notes=p.get("notes"),
                )
        
        # Fetch call details if agent_id is present (indicates agent-booked appointment)
        call_data = None
        agent_id = apt_data.get("agent_id")
        if agent_id:
            # Find calls with matching agent_id for this organization
            # Order by started_at desc to get most recent
            calls = await client.select(
                "calls",
                filters={
                    "agent_id": agent_id,
                    "organization_id": user.organization_id,
                },
                order="started_at.desc",
                limit=5,  # Get recent calls to find the right one
            )
            
            # Try to match by appointment date proximity or just use most recent
            if calls:
                # Use the most recent call with this agent
                c = calls[0]
                call_data = AppointmentCallSummary(
                    call_id=c["call_id"],
                    from_phone=c.get("from_phone", ""),
                    to_phone=c.get("to_phone", ""),
                    status=c.get("status", "unknown"),
                    started_at=c["started_at"],
                    ended_at=c.get("ended_at"),
                    duration_seconds=c.get("duration_seconds"),
                    summary=c.get("summary"),
                    has_transcript=bool(c.get("final_transcript_id") or c.get("rough_transcript_id")),
                )

    # Build enriched appointment
    enriched_apt = _enrich_appointment_with_service_type(apt_data, service_types_map)
    
    return AppointmentDetail(
        appointment_id=enriched_apt.appointment_id,
        organization_id=enriched_apt.organization_id,
        patient_id=enriched_apt.patient_id,
        provider_id=enriched_apt.provider_id,
        appointment_date=enriched_apt.appointment_date,
        appointment_time=enriched_apt.appointment_time,
        service_type_id=enriched_apt.service_type_id,
        service_type=enriched_apt.service_type,
        service_type_legacy=enriched_apt.service_type_legacy,
        agent_id=enriched_apt.agent_id,
        location_id=location_id,  # Use the location_id extracted from apt_data
        status=enriched_apt.status,
        created_at=enriched_apt.created_at,
        patient=patient_data,
        call=call_data,
    )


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
    location_id = str(data.location_id)

    async with get_user_scoped_client(user.access_token) as client:
        await ensure_location_access(user, client, str(data.location_id))
        # Validate service_type_id and get service type data
        service_type_data = await _validate_service_type_id(
            client,
            org_id,
            data.service_type_id,
            location_id=location_id,
        )
        duration_minutes = _get_duration_minutes(service_type_data)
        
        # Check for conflicts (same provider, date, time)
        conflicts = await client.select(
            "appointments",
            filters={
                "location_id": str(data.location_id),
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
            "location_id": str(data.location_id),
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
                "location_id": str(data.location_id),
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
            "location_id": str(apt_data.get("location_id")),
        },
        entity_type="appointment",
        entity_id=str(appointment_id),
        location_id=str(apt_data.get("location_id")),
        broadcast_scope="location",
    )

    # Trigger notifications in background (non-blocking)
    async with get_user_scoped_client(user.access_token) as client:
        # Fetch patient details for notifications
        patients = await client.select(
            "patients",
            filters={"patient_id": str(data.patient_id)},
            limit=1,
        )
        patient = patients[0] if patients else {}
        
        # Fetch provider name
        provider_name = None
        providers = await client.select(
            "providers",
            filters={"provider_id": str(data.provider_id)},
            limit=1,
        )
        if providers:
            provider_name = providers[0].get("name")
        
        # Fetch organization details
        orgs = await client.select(
            "organizations",
            filters={"organization_id": org_id},
            limit=1,
        )
        org = orgs[0] if orgs else {}
    
    trigger_appointment_notifications_background(
        appointment_id=str(appointment_id),
        organization_id=org_id,
        patient_id=str(data.patient_id),
        patient_name=patient.get("full_name", ""),
        patient_phone=patient.get("phone"),
        patient_email=patient.get("email"),
        appointment_date=str(data.appointment_date),
        appointment_time=str(data.appointment_time),
        provider_name=provider_name,
        service_name=service_type_data["name"],
        preparation_instructions=service_type_data.get("preparation_instructions"),
        org_twilio_phone=org.get("twilio_phone_number"),
        org_name=org.get("name"),
        org_email=org.get("email"),
        org_address=org.get("address"),
        org_phone=org.get("phone"),
    )

    return result


@router.post("/agent", response_model=AppointmentCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_appointment_from_agent(
    data: AppointmentCreateFromAgent,
    _: None = Depends(verify_agent_api_key),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    x_call_id: Optional[str] = Header(None, alias="X-Call-ID"),
):
    """
    Create appointment via AI agent.
    
    This endpoint is authenticated via X-API-Key header (AGENT_API_KEY).
    Uses the same core logic as the user endpoint but:
    - Requires organization_id in the request body
    - Uses admin-scoped database client
    - Optionally sends SMS/email confirmations based on request params
    
    **Authentication:** X-API-Key header with AGENT_API_KEY
    
    **Headers:**
    - `X-API-Key`: Required. Agent API key.
    - `Idempotency-Key`: Optional. Prevents duplicate appointment creation.
    - `X-Call-ID`: Optional. For tracing/logging purposes.
    
    **Idempotency:**
    - If `Idempotency-Key` is provided and matches a previous request, returns cached response.
    - Duplicate requests return 409 if same provider/date/time is already booked.
    
    **Triggers:**
    - Creates schedule block for the provider
    - Invalidates caches
    - Broadcasts WebSocket event
    - Sends SMS confirmation (if send_sms=true and org has Twilio number)
    - Sends email confirmation (if send_email=true and email is configured)
    """
    # Check idempotency key first (if provided)
    if idempotency_key:
        exists, cached_response = await check_idempotency_key(idempotency_key, namespace="appointments")
        if exists and cached_response:
            logger.info(f"Idempotency hit for appointment creation: {idempotency_key}")
            # Return as AppointmentCreateResponse
            return cached_response
    
    org_id = data.organization_id
    location_id = str(data.location_id)

    async with get_admin_scoped_client() as client:
        # Validate location exists for org
        locations = await client.select(
            "locations",
            filters={"organization_id": org_id, "location_id": location_id},
            limit=1,
        )
        if not locations:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Location not found for organization",
            )

        # Validate service_type_id and get service type data
        service_type_data = await _validate_service_type_id(
            client,
            org_id,
            data.service_type_id,
            location_id=location_id,
        )
        duration_minutes = _get_duration_minutes(service_type_data)
        
        # Check for conflicts (same provider, date, time)
        conflicts = await client.select(
            "appointments",
            filters={
                "provider_id": str(data.provider_id),
                "location_id": location_id,
                "appointment_date": data.appointment_date.isoformat(),
                "appointment_time": data.appointment_time.isoformat(),
                "status": "scheduled",
            },
        )

        if conflicts:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Appointment slot already booked",
            )

        # Create appointment
        insert_data = {
            "organization_id": org_id,
            "location_id": location_id,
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
            appointment_time_obj = (
                time.fromisoformat(apt_data["appointment_time"])
                if isinstance(apt_data["appointment_time"], str)
                else apt_data["appointment_time"]
            )
            
            appointment_datetime = timedelta(
                hours=appointment_time_obj.hour,
                minutes=appointment_time_obj.minute,
                seconds=appointment_time_obj.second
            )
            end_datetime = appointment_datetime + timedelta(minutes=duration_minutes)
            
            total_seconds = int(end_datetime.total_seconds())
            end_hour = total_seconds // 3600
            end_minute = (total_seconds % 3600) // 60
            end_second = total_seconds % 60
            end_time_obj = time(hour=end_hour, minute=end_minute, second=end_second)
            
            schedule_block_data = {
                "provider_id": str(data.provider_id),
                "organization_id": org_id,
                "location_id": location_id,
                "schedule_date": data.appointment_date.isoformat(),
                "start_time": appointment_time_obj.isoformat(),
                "end_time": end_time_obj.isoformat(),
                "is_blocked": True,
                "reason": f"Appointment: {service_type_data['name']}",
            }
            
            await client.insert("provider_schedules", schedule_block_data)
        except Exception as e:
            logger.warning(f"Failed to create schedule block for appointment {appointment_id}: {e}")
        
        # Fetch patient details
        patients = await client.select(
            "patients",
            filters={"patient_id": str(data.patient_id), "location_id": location_id},
            limit=1,
        )
        patient = patients[0] if patients else {}
        
        # Fetch provider name
        provider_name = None
        providers = await client.select(
            "providers",
            filters={"provider_id": str(data.provider_id), "location_id": location_id},
            limit=1,
        )
        if providers:
            provider_name = providers[0].get("name")
        
        # Fetch organization details
        orgs = await client.select(
            "organizations",
            filters={"organization_id": org_id},
            limit=1,
        )
        org = orgs[0] if orgs else {}
        
        service_types_map = {str(service_type_data["service_type_id"]): service_type_data}

    # Audit log
    audit_logger.info(
        json.dumps({
            "timestamp": dt.utcnow().isoformat(),
            "event": "appointment_created_by_agent",
            "appointment_id": str(appointment_id),
            "organization_id": org_id,
            "patient_id": str(data.patient_id),
            "provider_id": str(data.provider_id),
            "agent_id": data.agent_id,
            "location_id": str(apt_data.get("location_id")),
        })
    )

    # Invalidate caches
    await invalidate_appointments_cache(org_id)
    await invalidate_analytics_cache(org_id)

    # Enrich appointment for response
    result = _enrich_appointment_with_service_type(apt_data, service_types_map)

    # Broadcast WebSocket event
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
            "source": "agent",
            "location_id": str(apt_data.get("location_id")),
        },
        entity_type="appointment",
        location_id=str(apt_data.get("location_id")),
        broadcast_scope="location",
        entity_id=str(appointment_id),
    )

    # Send notifications (sync for agent to return status)
    notification_results = {"sms": {}, "email": {}}
    
    if data.send_sms or data.send_email:
        from app.utils.notifications import send_appointment_notifications
        
        notification_results = await send_appointment_notifications(
            appointment_id=str(appointment_id),
            organization_id=org_id,
            patient_id=str(data.patient_id),
            patient_name=patient.get("full_name", ""),
            patient_phone=patient.get("phone"),
            patient_email=patient.get("email"),
            appointment_date=str(data.appointment_date),
            appointment_time=str(data.appointment_time),
            provider_name=provider_name,
            service_name=service_type_data["name"],
            preparation_instructions=service_type_data.get("preparation_instructions"),
            org_twilio_phone=org.get("twilio_phone_number"),
            org_name=org.get("name"),
            org_email=org.get("email"),
            org_address=org.get("address"),
            org_phone=org.get("phone"),
            send_sms=data.send_sms,
            send_email=data.send_email,
        )

    response = AppointmentCreateResponse(
        appointment=result,
        notifications=notification_results,
    )
    
    # Store in idempotency cache if key was provided
    if idempotency_key:
        await store_idempotency_key(
            idempotency_key,
            response.model_dump(mode="json"),
            namespace="appointments",
        )
    
    return response


# =============================================================================
# AGENT LOOKUP & CANCEL ENDPOINTS
# =============================================================================

@router.post(
    "/agent/lookup",
    response_model=AppointmentLookupResponse,
    dependencies=[Depends(verify_agent_api_key)],
    tags=["agent"],
)
async def lookup_appointments_from_agent(data: AppointmentLookupRequest):
    """
    Look up appointments for a patient.
    
    **Authentication:** Requires X-API-Key header with valid agent API key.
    
    **Lookup Methods:**
    - By `patient_id` directly (most efficient)
    - By `phone` to find patient first
    - By `name` to find patient first
    
    **Response:**
    - Returns list of appointments for the patient
    - Defaults to future appointments only
    - Set `include_past=true` for all appointments
    """
    org_id = data.organization_id
    location_id = str(data.location_id)
    
    async with get_admin_scoped_client() as client:
        patient_id = None
        patient_name = None
        
        # Resolve patient_id
        if data.patient_id:
            patient_id = str(data.patient_id)
            # Get patient name
            patients = await client.select(
                "patients",
                filters={"patient_id": patient_id, "organization_id": org_id, "location_id": location_id},
                limit=1,
            )
            if patients:
                patient_name = patients[0].get("full_name")
        
        elif data.phone:
            # Normalize phone and lookup
            from app.routers.patients import _normalize_phone
            normalized_phone = _normalize_phone(data.phone)
            patients = await client.select(
                "patients",
                filters={"organization_id": org_id, "location_id": location_id, "phone": normalized_phone},
                limit=1,
            )
            if patients:
                patient_id = str(patients[0]["patient_id"])
                patient_name = patients[0].get("full_name")
        
        elif data.name:
            # Search by name
            all_patients = await client.select(
                "patients",
                filters={"organization_id": org_id, "location_id": location_id},
            )
            name_lower = data.name.lower()
            matches = [
                p for p in all_patients
                if name_lower in (p.get("full_name") or "").lower()
            ]
            if len(matches) == 1:
                patient_id = str(matches[0]["patient_id"])
                patient_name = matches[0].get("full_name")
            elif len(matches) > 1:
                # Multiple matches - return empty with message
                return AppointmentLookupResponse(
                    patient_id=None,
                    patient_name=None,
                    appointments=[],
                    total_count=0,
                )
        
        if not patient_id:
            return AppointmentLookupResponse(
                patient_id=None,
                patient_name=None,
                appointments=[],
                total_count=0,
            )
        
        # Fetch appointments for patient
        appointments = await client.select(
            "appointments",
            filters={"patient_id": patient_id, "organization_id": org_id, "location_id": location_id},
            order="appointment_date.asc,appointment_time.asc",
        )
        
        # Filter by date
        today = date.today()
        if not data.include_past:
            appointments = [
                a for a in appointments
                if date.fromisoformat(a["appointment_date"]) >= today
                and a.get("status") not in ["cancelled", "completed", "no_show"]
            ]
        
        # Limit results
        appointments = appointments[:data.limit]
        
        # Fetch provider and service type names
        provider_ids = {str(a["provider_id"]) for a in appointments if a.get("provider_id")}
        service_type_ids = {str(a["service_type_id"]) for a in appointments if a.get("service_type_id")}
        
        providers_map = {}
        if provider_ids:
            providers = await client.select(
                "providers",
                filters={"organization_id": org_id, "location_id": location_id},
            )
            providers_map = {str(p["provider_id"]): p["name"] for p in providers}
        
        service_types_map = {}
        if service_type_ids:
            service_types = await client.select(
                "service_types",
                filters={"organization_id": org_id, "location_id": location_id},
            )
            service_types_map = {str(st["service_type_id"]): st["name"] for st in service_types}
        
        # Build response
        items = []
        for a in appointments:
            items.append(AppointmentLookupItem(
                appointment_id=a["appointment_id"],
                appointment_date=a["appointment_date"],
                appointment_time=a["appointment_time"],
                service_type=service_types_map.get(str(a.get("service_type_id"))),
                provider_name=providers_map.get(str(a.get("provider_id"))),
                status=a.get("status", "scheduled"),
            ))
        
        return AppointmentLookupResponse(
            patient_id=UUID(patient_id),
            patient_name=patient_name,
            appointments=items,
            total_count=len(items),
        )


@router.post(
    "/agent/cancel",
    response_model=AppointmentCancelResponse,
    dependencies=[Depends(verify_agent_api_key)],
    tags=["agent"],
)
async def cancel_appointment_from_agent(data: AppointmentCancelRequest):
    """
    Cancel an appointment with optional verification.
    
    **Authentication:** Requires X-API-Key header with valid agent API key.
    
    **Verification:**
    - If `patient_id`, `phone`, or `name` provided, verifies they match the appointment
    - Prevents accidental cancellation of wrong appointment
    
    **Response:**
    - `success: true` — Appointment cancelled
    - `success: false, error: "already_cancelled"` — Already cancelled
    - `success: false, error: "verification_failed"` — Patient info doesn't match
    """
    org_id = data.organization_id
    location_id = str(data.location_id)
    
    async with get_admin_scoped_client() as client:
        # Fetch appointment
        appointments = await client.select(
            "appointments",
            filters={
                "appointment_id": str(data.appointment_id),
                "organization_id": org_id,
                "location_id": location_id,
            },
            limit=1,
        )
        
        if not appointments:
            return AppointmentCancelResponse(
                success=False,
                error="not_found",
                message="Appointment not found",
            )
        
        apt = appointments[0]
        
        # Check if already cancelled
        if apt.get("status") == "cancelled":
            return AppointmentCancelResponse(
                success=False,
                appointment_id=apt["appointment_id"],
                cancelled_date=apt["appointment_date"],
                cancelled_time=apt["appointment_time"],
                error="already_cancelled",
                message="This appointment was already cancelled",
            )
        
        # Verification if requested
        apt_patient_id = str(apt.get("patient_id"))
        
        if data.patient_id and str(data.patient_id) != apt_patient_id:
            return AppointmentCancelResponse(
                success=False,
                error="verification_failed",
                message="Patient ID does not match appointment",
            )
        
        if data.phone or data.name:
            # Fetch patient to verify
            patients = await client.select(
                "patients",
                filters={"patient_id": apt_patient_id, "location_id": location_id},
                limit=1,
            )
            
            if patients:
                patient = patients[0]
                
                if data.phone:
                    from app.routers.patients import _normalize_phone
                    normalized = _normalize_phone(data.phone)
                    if patient.get("phone") != normalized:
                        return AppointmentCancelResponse(
                            success=False,
                            error="verification_failed",
                            message="Phone number does not match patient on appointment",
                        )
                
                if data.name:
                    if data.name.lower() not in (patient.get("full_name") or "").lower():
                        return AppointmentCancelResponse(
                            success=False,
                            error="verification_failed",
                            message="Patient name does not match appointment",
                        )
        
        # Get service type name for response
        service_type_name = None
        if apt.get("service_type_id"):
            service_types = await client.select(
                "service_types",
                filters={
                    "service_type_id": str(apt["service_type_id"]),
                    "location_id": location_id,
                },
                limit=1,
            )
            if service_types:
                service_type_name = service_types[0].get("name")
        
        # Cancel the appointment
        await client.update(
            "appointments",
            {"appointment_id": str(data.appointment_id), "location_id": location_id},
            {"status": "cancelled"},
        )
        
        # Delete schedule block
        try:
            blocks = await client.select(
                "provider_schedules",
                filters={
                    "provider_id": str(apt["provider_id"]),
                    "location_id": location_id,
                    "schedule_date": apt["appointment_date"],
                    "start_time": apt["appointment_time"],
                    "is_blocked": True,
                },
            )
            for block in blocks:
                if "Appointment:" in (block.get("reason") or ""):
                    await client.delete("provider_schedules", {"schedule_id": block["schedule_id"]})
        except Exception as e:
            logger.warning(f"Failed to delete schedule block: {e}")
        
        # Invalidate caches
        await invalidate_appointments_cache(org_id, str(data.appointment_id))
        await invalidate_analytics_cache(org_id)
        
        # Broadcast event
        await ws_manager.broadcast_event(
            organization_id=org_id,
            event_type="appointment_cancelled",
            data={
                "appointment_id": str(apt["appointment_id"]),
                "source": "agent",
            },
            entity_type="appointment",
            entity_id=str(apt["appointment_id"]),
        )
        
        # Send cancellation notification (background task)
        try:
            # Fetch patient details for notification
            patient_id = apt.get("patient_id")
            patients = await client.select(
                "patients",
                filters={"patient_id": str(patient_id), "location_id": location_id},
                limit=1,
            ) if patient_id else []
            
            patient = patients[0] if patients else {}
            
            # Fetch organization details
            orgs = await client.select(
                "organizations",
                filters={"organization_id": org_id},
                limit=1,
            )
            org = orgs[0] if orgs else {}
            
            from app.utils.event_notifications import send_appointment_cancellation_notification
            await send_appointment_cancellation_notification(
                appointment_id=str(apt["appointment_id"]),
                organization_id=org_id,
                patient_id=str(patient_id) if patient_id else "",
                patient_name=patient.get("full_name", "Patient"),
                patient_phone=patient.get("phone"),
                patient_email=patient.get("email"),
                appointment_date=str(apt.get("appointment_date")),
                appointment_time=str(apt.get("appointment_time", "")),
                service_name=service_type_name,
                practice_name=org.get("name"),
                practice_phone=org.get("phone"),
                org_twilio_phone=org.get("twilio_phone_number"),
                cancellation_reason=data.reason,
                send_sms=True,
                send_email=True,
            )
        except Exception as e:
            logger.warning(f"Failed to send cancellation notification: {e}")
        
        return AppointmentCancelResponse(
            success=True,
            appointment_id=apt["appointment_id"],
            cancelled_date=apt["appointment_date"],
            cancelled_time=apt["appointment_time"],
            service_type=service_type_name,
            message="Appointment cancelled successfully",
        )


# =============================================================================
# USER ENDPOINTS
# =============================================================================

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
        # Get current appointment to get location_id
        current = await client.select(
            "appointments",
            filters={
                "appointment_id": str(appointment_id),
                "organization_id": user.organization_id,
            },
            limit=1,
        )
        current_location_id = None
        if current:
            current_location_id = current[0].get("location_id")
            if current_location_id:
                await ensure_location_access(user, client, str(current_location_id))
        
        # Validate service_type_id if being updated
        if "service_type_id" in update_data and update_data["service_type_id"]:
            location_id_str = str(current_location_id) if current_location_id else None
            service_type_data = await _validate_service_type_id(
                client, org_id, UUID(update_data["service_type_id"]), location_id=location_id_str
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
                    location_id_str = str(current_location_id) if current_location_id else None
                    service_type_data = await _validate_service_type_id(
                        client, org_id, UUID(str(current_service_type_id)), location_id=location_id_str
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
                "location_id": str(current_location_id) if current_location_id else None,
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

        # Fetch service types map for response enrichment (with location_id if available)
        apt_location_id = appointments[0].get("location_id")
        location_id_str = str(apt_location_id) if apt_location_id else None
        service_types_map = await _fetch_service_types_map(client, org_id, location_id=location_id_str)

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

        # Fetch service types map for response enrichment (with location_id if available)
        apt_location_id = appointments[0].get("location_id")
        location_id_str = str(apt_location_id) if apt_location_id else None
        service_types_map = await _fetch_service_types_map(client, org_id, location_id=location_id_str)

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

    # Send cancellation notification (background task)
    try:
        # Fetch patient and organization details for notification
        async with get_user_scoped_client(user.access_token) as client:
            patient_id = apt_data.get("patient_id")
            patients = await client.select(
                "patients",
                filters={"patient_id": str(patient_id)},
                limit=1,
            ) if patient_id else []
            
            patient = patients[0] if patients else {}
            
            # Fetch organization details
            orgs = await client.select(
                "organizations",
                filters={"organization_id": org_id},
                limit=1,
            )
            org = orgs[0] if orgs else {}
            
            # Fetch service type name
            service_type_name = result.service_type.name if result.service_type else None
            
            from app.utils.event_notifications import send_appointment_cancellation_notification
            await send_appointment_cancellation_notification(
                appointment_id=str(appointment_id),
                organization_id=org_id,
                patient_id=str(patient_id) if patient_id else "",
                patient_name=patient.get("full_name", "Patient"),
                patient_phone=patient.get("phone"),
                patient_email=patient.get("email"),
                appointment_date=str(apt_data.get("appointment_date")),
                appointment_time=str(apt_data.get("appointment_time", "")),
                service_name=service_type_name,
                practice_name=org.get("name"),
                practice_phone=org.get("phone"),
                org_twilio_phone=org.get("twilio_phone_number"),
                cancellation_reason=None,  # Could add reason field later
                send_sms=True,
                send_email=True,
            )
    except Exception as e:
        logger.warning(f"Failed to send cancellation notification: {e}")

    return result


# =============================================================================
# PUBLIC PATIENT VERIFICATION ENDPOINTS (No Auth Required)
# =============================================================================

class RequestVerificationRequest(BaseModel):
    """Request body for requesting verification code."""
    # No fields needed - appointment_id comes from URL path


class RequestVerificationResponse(BaseModel):
    """Response for verification code request."""
    success: bool
    message: str
    masked_email: Optional[str] = None
    expires_in_minutes: int = 10


class VerifyCodeRequest(BaseModel):
    """Request body for verifying code."""
    code: str = Field(description="6-digit verification code", min_length=6, max_length=6)


class VerifyCodeResponse(BaseModel):
    """Response for successful verification - returns appointment details."""
    success: bool
    message: str
    appointment: Optional[AppointmentDetail] = None


def _mask_email(email: str) -> str:
    """Mask email for display (e.g., j***n@g***.com)."""
    if not email or "@" not in email:
        return "***@***.***"
    
    local, domain = email.split("@", 1)
    domain_parts = domain.rsplit(".", 1)
    
    # Mask local part
    if len(local) <= 2:
        masked_local = local[0] + "***"
    else:
        masked_local = local[0] + "***" + local[-1]
    
    # Mask domain
    if len(domain_parts) == 2:
        domain_name, tld = domain_parts
        if len(domain_name) <= 2:
            masked_domain = domain_name[0] + "***"
        else:
            masked_domain = domain_name[0] + "***"
        return f"{masked_local}@{masked_domain}.{tld}"
    
    return f"{masked_local}@***.***"


@router.post("/{appointment_id}/request-verification", response_model=RequestVerificationResponse)
async def request_appointment_verification(
    appointment_id: UUID,
):
    """
    Request a verification code to view appointment details.
    
    This is a PUBLIC endpoint (no auth required).
    Sends a 6-digit verification code to the patient's email.
    
    The frontend should:
    1. Call this endpoint when the patient verification page loads
    2. Display a message saying "We've sent a code to your email"
    3. Show an input field for the code
    4. Call /appointments/{id}/verify-code with the entered code
    """
    from app.utils.verification import (
        create_email_verification_code,
        send_verification_email,
        normalize_email,
    )
    from app.utils.email import is_email_configured
    
    async with get_admin_scoped_client() as client:
        # Fetch appointment
        appointments = await client.select(
            "appointments",
            filters={"appointment_id": str(appointment_id)},
            limit=1,
        )
        
        if not appointments:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )
        
        apt_data = appointments[0]
        patient_id = apt_data.get("patient_id")
        org_id = apt_data.get("organization_id")
        
        if not patient_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Appointment has no associated patient",
            )
        
        # Fetch patient email
        patients = await client.select(
            "patients",
            filters={"patient_id": str(patient_id)},
            limit=1,
        )
        
        if not patients:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found",
            )
        
        patient = patients[0]
        patient_email = patient.get("email")
        patient_name = patient.get("full_name", "")
        
        if not patient_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Patient has no email on file. Please contact the office.",
            )
        
        normalized = normalize_email(patient_email)
        if not normalized:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid patient email format",
            )
        
        # Check if email is configured
        if not is_email_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Email service is not configured",
            )
        
        # Fetch organization for practice name
        practice_name = None
        if org_id:
            orgs = await client.select(
                "organizations",
                filters={"organization_id": str(org_id)},
                limit=1,
            )
            if orgs:
                practice_name = orgs[0].get("name")
        
        # Create verification code
        try:
            pin, expires_at = await create_email_verification_code(
                email=patient_email,
                context="appointment_view",
                entity_id=appointment_id,
            )
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(e),
            )
        
        # Send verification email
        success, message = await send_verification_email(
            email=patient_email,
            pin=pin,
            context="appointment_view",
            practice_name=practice_name,
            patient_name=patient_name,
            appointment_date=str(apt_data.get("appointment_date", "")),
            appointment_time=str(apt_data.get("appointment_time", "")),
        )
        
        if not success:
            logger.error(f"Failed to send verification email: {message}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to send verification code. Please try again.",
            )
        
        logger.info(f"Sent appointment verification code to {_mask_email(patient_email)} for appointment {appointment_id}")
        
        return RequestVerificationResponse(
            success=True,
            message="Verification code sent to your email",
            masked_email=_mask_email(patient_email),
            expires_in_minutes=10,
        )


@router.post("/{appointment_id}/verify-code", response_model=VerifyCodeResponse)
async def verify_appointment_code(
    appointment_id: UUID,
    data: VerifyCodeRequest,
):
    """
    Verify code and return appointment details.
    
    This is a PUBLIC endpoint (no auth required).
    Validates the verification code and returns full appointment details.
    
    The frontend should:
    1. Call this endpoint with the code entered by the patient
    2. On success, display the appointment details
    3. On failure, show the error message and allow retry
    """
    from app.utils.verification import verify_email_verification_code
    
    async with get_admin_scoped_client() as client:
        # Fetch appointment first to get patient email
        appointments = await client.select(
            "appointments",
            filters={"appointment_id": str(appointment_id)},
            limit=1,
        )
        
        if not appointments:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )
        
        apt_data = appointments[0]
        patient_id = apt_data.get("patient_id")
        org_id = apt_data.get("organization_id")
        location_id = apt_data.get("location_id")
        
        if not patient_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Appointment has no associated patient",
            )
        
        # Fetch patient email
        patients = await client.select(
            "patients",
            filters={"patient_id": str(patient_id)},
            limit=1,
        )
        
        if not patients:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found",
            )
        
        patient = patients[0]
        patient_email = patient.get("email")
        
        if not patient_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Patient has no email on file",
            )
        
        # Verify the code
        success, error = await verify_email_verification_code(
            email=patient_email,
            code=data.code,
            context="appointment_view",
            entity_id=appointment_id,
            mark_as_used=True,
        )
        
        if not success:
            return VerifyCodeResponse(
                success=False,
                message=error or "Invalid verification code",
                appointment=None,
            )
        
        # Code verified - build full appointment response
        # Fetch service types for enrichment
        location_id_str = str(location_id) if location_id else None
        service_types_map = await _fetch_service_types_map(client, str(org_id), location_id=location_id_str)
        
        # Build patient data
        patient_data = AppointmentPatient(
            patient_id=patient["patient_id"],
            full_name=patient.get("full_name", "Unknown"),
            email=patient.get("email"),
            phone=patient.get("phone"),
            date_of_birth=patient.get("date_of_birth"),
            address=patient.get("address"),
            insurance_provider=patient.get("insurance_provider"),
            insurance_id=patient.get("insurance_id"),
            notes=patient.get("notes"),
        )
        
        # Fetch provider info (optional)
        provider_id = apt_data.get("provider_id")
        provider_name = None
        if provider_id:
            providers = await client.select(
                "providers",
                filters={"provider_id": str(provider_id)},
                limit=1,
            )
            if providers:
                provider_name = providers[0].get("full_name")
        
        # Fetch location info (optional)
        location_name = None
        if location_id:
            locations = await client.select(
                "locations",
                filters={"location_id": str(location_id)},
                limit=1,
            )
            if locations:
                location_name = locations[0].get("name")
        
        # Enrich appointment with service type
        enriched_apt = _enrich_appointment_with_service_type(apt_data, service_types_map)
        
        # Build response
        appointment_detail = AppointmentDetail(
            appointment_id=enriched_apt.appointment_id,
            organization_id=enriched_apt.organization_id,
            patient_id=enriched_apt.patient_id,
            provider_id=enriched_apt.provider_id,
            appointment_date=enriched_apt.appointment_date,
            appointment_time=enriched_apt.appointment_time,
            service_type_id=enriched_apt.service_type_id,
            service_type=enriched_apt.service_type,
            service_type_legacy=enriched_apt.service_type_legacy,
            agent_id=enriched_apt.agent_id,
            location_id=location_id,
            status=enriched_apt.status,
            created_at=enriched_apt.created_at,
            patient=patient_data,
            call=None,  # Don't expose call details to patients
        )
        
        logger.info(f"Patient verified appointment {appointment_id} via email code")
        
        return VerifyCodeResponse(
            success=True,
            message="Verification successful",
            appointment=appointment_detail,
        )

