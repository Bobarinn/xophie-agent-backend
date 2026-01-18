"""Provider routes with caching and real-time updates."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status, Query
from uuid import UUID
from datetime import date, timedelta, time as time_type, datetime
from typing import List, Optional, Dict
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.location_access import build_location_filters, ensure_location_access
from app.auth.api_key import verify_agent_api_key
from app.schemas.provider import Provider, ProviderCreate, ProviderUpdate, ProviderServiceType
from app.schemas.provider_schedule import (
    ProviderScheduleBlock,
    ProviderScheduleBlockCreate,
    ProviderScheduleBlockUpdate,
    ProviderScheduleResponse,
    ProviderScheduleDayResponse,
    AvailableSlotsRequest,
    AvailableSlotsResponse,
    AvailableSlot,
    TimeOfDay,
)
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit
from app.utils.websocket_manager import manager as ws_manager
from app.utils.cache import (
    _cache,
    entity_cache_key,
    invalidate_providers_cache,
    CACHE_TTL,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/providers", tags=["providers"])


# =============================================================================
# HELPER FUNCTIONS FOR SERVICE TYPES
# =============================================================================

async def _fetch_service_types_map(
    client,
    org_id: str,
    location_id: Optional[str] = None,
) -> Dict[str, dict]:
    """Fetch all service types for an organization (optionally scoped by location) and return as a map."""
    filters = {"organization_id": org_id, "is_active": True}
    if location_id:
        filters["location_id"] = location_id
    service_types = await client.select(
        "service_types",
        filters=filters,
    )
    return {str(st["service_type_id"]): st for st in service_types}


async def _enrich_provider_with_service_types(
    provider_data: dict,
    service_types_map: Dict[str, dict],
) -> Provider:
    """
    Enrich provider data with expanded service type information.
    
    Args:
        provider_data: Raw provider data from database
        service_types_map: Map of service_type_id -> service_type data
    
    Returns:
        Provider schema with populated service_types list
    """
    service_type_ids = provider_data.get("service_type_ids") or []
    
    # Build expanded service types list
    expanded_service_types = []
    for st_id in service_type_ids:
        st_id_str = str(st_id)
        if st_id_str in service_types_map:
            st = service_types_map[st_id_str]
            expanded_service_types.append(ProviderServiceType(
                service_type_id=st["service_type_id"],
                name=st["name"],
                duration_minutes=st["duration_minutes"],
                color=st.get("color"),
            ))
    
    return Provider(
        provider_id=provider_data["provider_id"],
        organization_id=provider_data["organization_id"],
        name=provider_data["name"],
        service_type_ids=[UUID(str(id)) for id in service_type_ids],
        service_types=expanded_service_types,
        service_types_legacy=provider_data.get("service_types_legacy"),
        working_hours=provider_data.get("working_hours", {}),
        location_id=UUID(str(provider_data["location_id"])) if provider_data.get("location_id") is not None else None,
        created_at=provider_data["created_at"],
    )


async def _validate_service_type_ids(
    client,
    org_id: str,
    service_type_ids: List[UUID],
) -> None:
    """Validate that all service_type_ids belong to the organization."""
    if not service_type_ids:
        return
    
    # Fetch service types for validation
    service_types = await client.select(
        "service_types",
        filters={"organization_id": org_id},
        select="service_type_id",
    )
    valid_ids = {str(st["service_type_id"]) for st in service_types}
    
    # Check each provided ID
    invalid_ids = [str(id) for id in service_type_ids if str(id) not in valid_ids]
    if invalid_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid service_type_ids: {invalid_ids}. IDs must belong to this organization.",
        )


# =============================================================================
# AGENT ENDPOINTS
# =============================================================================

@router.get(
    "/agent",
    response_model=list[Provider],
    dependencies=[Depends(verify_agent_api_key)],
    tags=["agent"],
)
async def list_providers_for_agent(
    organization_id: UUID = Query(..., description="Organization ID"),
    location_id: UUID = Query(..., description="Location ID"),
    service_type_id: Optional[UUID] = Query(None, description="Filter by service type ID"),
):
    """
    List providers for the AI agent.
    
    **Authentication:** Requires X-API-Key header with valid agent API key.
    
    **Query Parameters:**
    - `organization_id`: Required. The organization to list providers for.
    - `service_type_id`: Optional. Filter to providers offering this service type.
    
    **Response:**
    Returns list of providers with their service types, working hours, etc.
    This endpoint shares the same enrichment logic as the user endpoint.
    """
    org_id = str(organization_id)
    location_id_str = str(location_id)
    
    async with get_admin_scoped_client() as client:
        providers = await client.select(
            "providers",
            filters={"organization_id": org_id, "location_id": location_id_str},
            order="name.asc",
        )
        
        # Apply service_type_id filter if provided
        if service_type_id:
            service_type_id_str = str(service_type_id)
            providers = [
                p for p in providers
                if service_type_id_str in [str(st_id) for st_id in (p.get("service_type_ids") or [])]
            ]
        
        # Fetch service types for enrichment
        service_types_map = await _fetch_service_types_map(client, org_id, location_id_str)
    
    # Enrich providers with service type details
    result = [
        await _enrich_provider_with_service_types(provider, service_types_map)
        for provider in providers
    ]
    
    return result


@router.post(
    "/agent/available-slots",
    response_model=AvailableSlotsResponse,
    dependencies=[Depends(verify_agent_api_key)],
    tags=["agent"],
)
async def get_available_slots_for_agent(request: AvailableSlotsRequest):
    """
    Get available appointment slots for the LiveKit agent.
    
    This endpoint is DURATION-AWARE: it uses the service type's duration_minutes
    to check for overlaps with existing appointments and blocked times.
    
    **Authentication**: Requires AGENT_API_KEY header.
    
    **REQUIRED**: service_type - Used to determine appointment duration for overlap checking.
    
    **Use Cases**:
    - "I need a cleaning appointment" → service_type="cleaning"
    - "When can I see Dr. Smith for a root canal?" → service_type + provider_id
    - "Can I come in tomorrow morning for a checkup?" → service_type + date + time_of_day
    
    **Duration-Aware Logic**:
    - Looks up service type to get duration_minutes (e.g., cleaning = 45 min)
    - For each potential slot, checks if the ENTIRE duration block is free
    - Considers existing appointments' durations when checking overlaps
    - Respects min_notice_hours from service type
    
    **Time of Day Options**:
    - morning: 06:00 - 12:00
    - afternoon: 12:00 - 17:00
    - evening: 17:00 - 21:00
    - any: All times (default)
    """
    org_id = str(request.organization_id)
    location_id = str(request.location_id)
    
    async with get_admin_scoped_client() as client:
        # =================================================================
        # STEP 1: Look up service type (REQUIRED for duration)
        # =================================================================
        service_type_lower = request.service_type.lower()
        
        service_types_result = await client.select(
            "service_types",
            filters={"organization_id": org_id, "location_id": location_id, "is_active": True},
        )
        
        # Find matching service type (case-insensitive partial match)
        matched_service_type = None
        for st in service_types_result:
            if service_type_lower in st["name"].lower() or st["name"].lower() in service_type_lower:
                matched_service_type = st
                break
        
        if not matched_service_type:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Service type '{request.service_type}' not found. Please check available services.",
            )
        
        service_type_id = str(matched_service_type["service_type_id"])
        duration_minutes = matched_service_type.get("duration_minutes", 30)
        min_notice_hours = matched_service_type.get("min_notice_hours", 0)
        service_type_name = matched_service_type["name"]
        
        logger.info(f"Found service type: {service_type_name} (duration={duration_minutes}min, min_notice={min_notice_hours}h)")
        
        # =================================================================
        # STEP 2: Determine date range
        # =================================================================
        today = date.today()
        now = datetime.now()
        
        if request.specific_date:
            start_date = request.specific_date
            end_date = request.specific_date
        else:
            start_date = request.start_date or today
            end_date = request.end_date or (start_date + timedelta(days=14))
        
        # Validate date range
        if end_date < start_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="end_date must be after or equal to start_date",
            )
        
        if start_date < today:
            start_date = today
        
        # Limit date range
        max_days = 60
        if (end_date - start_date).days > max_days:
            end_date = start_date + timedelta(days=max_days)
        
        # =================================================================
        # STEP 3: Calculate minimum booking time (based on min_notice_hours)
        # =================================================================
        min_booking_datetime = now + timedelta(hours=min_notice_hours)
        
        # =================================================================
        # STEP 4: Get time bounds
        # =================================================================
        min_time, max_time = _get_time_bounds(
            time_of_day=request.time_of_day,
            min_time=request.min_time,
            max_time=request.max_time,
        )
        
        # =================================================================
        # STEP 5: Get providers offering this service
        # =================================================================
        provider_filters = {"organization_id": org_id, "location_id": location_id}
        if request.provider_id:
            provider_filters["provider_id"] = str(request.provider_id)
        
        providers = await client.select(
            "providers",
            filters=provider_filters,
            order="name.asc",
        )
        
        # Filter to providers that offer this service type
        providers = [
            p for p in providers
            if service_type_id in [str(st_id) for st_id in (p.get("service_type_ids") or [])]
        ]
        
        if not providers:
            return AvailableSlotsResponse(
                slots=[],
                total_found=0,
                filters_applied=_build_filters_applied(request),
                message=f"No providers found offering '{service_type_name}'.",
                service_type_id=matched_service_type["service_type_id"],
                service_type_name=service_type_name,
                service_duration_minutes=duration_minutes,
            )
        
        provider_ids = [str(p["provider_id"]) for p in providers]
        
        # =================================================================
        # STEP 6: Fetch existing appointments WITH their durations
        # =================================================================
        existing_appointments = await client.select(
            "appointments",
            filters={"organization_id": org_id, "location_id": location_id},
            order="appointment_date.asc,appointment_time.asc",
        )
        
        # Filter to date range, active status, and matching providers
        appointments_in_range = [
            a for a in existing_appointments
            if start_date <= date.fromisoformat(a["appointment_date"]) <= end_date
            and str(a["provider_id"]) in provider_ids
            and a.get("status") not in ["cancelled", "no_show"]
        ]
        
        # Build appointment info with durations for overlap checking
        # Format: {(provider_id, date): [(start_time, end_time), ...]}
        appointments_by_provider_date = {}
        for apt in appointments_in_range:
            pid = str(apt["provider_id"])
            apt_date = apt["appointment_date"]
            apt_time_str = apt["appointment_time"]
            
            # Parse appointment time
            if isinstance(apt_time_str, str):
                apt_time_parts = apt_time_str.split(":")
                apt_start = time_type(int(apt_time_parts[0]), int(apt_time_parts[1]))
            else:
                apt_start = apt_time_str
            
            # Get appointment duration from its service type
            apt_service_type_id = apt.get("service_type_id")
            apt_duration = 30  # Default fallback
            
            if apt_service_type_id and str(apt_service_type_id) in {str(st["service_type_id"]) for st in service_types_result}:
                for st in service_types_result:
                    if str(st["service_type_id"]) == str(apt_service_type_id):
                        apt_duration = st.get("duration_minutes", 30)
                        break
            
            # Calculate end time
            apt_start_dt = datetime.combine(date.today(), apt_start)
            apt_end_dt = apt_start_dt + timedelta(minutes=apt_duration)
            apt_end = apt_end_dt.time()
            
            key = (pid, apt_date)
            if key not in appointments_by_provider_date:
                appointments_by_provider_date[key] = []
            appointments_by_provider_date[key].append((apt_start, apt_end))
        
        # =================================================================
        # STEP 7: Fetch blocked schedules
        # =================================================================
        all_blocks = []
        for pid in provider_ids:
            blocks = await client.select(
                "provider_schedules",
                filters={
                    "provider_id": pid,
                    "organization_id": org_id,
                    "location_id": location_id,
                    "is_blocked": True,
                },
            )
            all_blocks.extend(blocks)
        
        # Filter blocks to date range
        blocks_by_provider_date = {}
        for block in all_blocks:
            block_date = block["schedule_date"]
            if isinstance(block_date, str):
                block_date_obj = date.fromisoformat(block_date)
            else:
                block_date_obj = block_date
            
            if start_date <= block_date_obj <= end_date:
                key = (str(block["provider_id"]), block["schedule_date"])
                if key not in blocks_by_provider_date:
                    blocks_by_provider_date[key] = []
                blocks_by_provider_date[key].append(block)
        
        # =================================================================
        # STEP 8: Fetch service types map for response enrichment
        # =================================================================
        service_types_map = {str(st["service_type_id"]): st for st in service_types_result}
        
        # =================================================================
        # STEP 9: Generate available slots (DURATION-AWARE)
        # =================================================================
        all_slots = []
        current_date = start_date
        
        while current_date <= end_date:
            day_name = current_date.strftime("%A").lower()
            
            for provider in providers:
                pid = str(provider["provider_id"])
                working_hours = provider.get("working_hours", {})
                day_hours = working_hours.get(day_name, {})
                
                # Check if provider works this day
                if not day_hours:
                    continue
                
                if day_hours.get("available") is False:
                    continue
                
                working_start = day_hours.get("start")
                working_end = day_hours.get("end")
                
                if not working_start or not working_end:
                    continue
                
                # Get existing appointments for this provider/date
                apt_key = (pid, current_date.isoformat())
                day_appointments = appointments_by_provider_date.get(apt_key, [])
                
                # Get blocked times for this provider/date
                day_blocks = blocks_by_provider_date.get(apt_key, [])
                
                # Generate slots with duration-aware overlap checking
                slots = _generate_duration_aware_slots(
                    working_start=working_start,
                    working_end=working_end,
                    min_time=min_time,
                    max_time=max_time,
                    duration_minutes=duration_minutes,
                    existing_appointments=day_appointments,
                    blocked_times=day_blocks,
                    slot_date=current_date,
                    min_booking_datetime=min_booking_datetime,
                )
                
                # Get provider's service type names for response
                provider_service_type_ids = provider.get("service_type_ids") or []
                service_type_names = [
                    service_types_map[str(st_id)]["name"]
                    for st_id in provider_service_type_ids
                    if str(st_id) in service_types_map
                ]
                
                for slot_time in slots:
                    all_slots.append(AvailableSlot(
                        provider_id=provider["provider_id"],
                        provider_name=provider["name"],
                        service_types=service_type_names,
                        slot_date=current_date,
                        slot_time=slot_time,
                        datetime_iso=f"{current_date.isoformat()}T{slot_time}:00",
                        duration_minutes=duration_minutes,
                    ))
            
            current_date += timedelta(days=1)
        
        # Sort by datetime (earliest first)
        all_slots.sort(key=lambda s: s.datetime_iso)
        
        # Apply limit
        total_found = len(all_slots)
        limited_slots = all_slots[:request.limit]
        
        # Build response message
        if total_found == 0:
            message = f"No available slots found for {service_type_name} ({duration_minutes} min) matching your criteria."
        elif total_found == 1:
            slot = limited_slots[0]
            message = f"Found 1 available slot for {service_type_name}: {slot.slot_date.strftime('%A, %B %d')} at {slot.slot_time} with {slot.provider_name}."
        else:
            earliest = limited_slots[0]
            message = f"Found {total_found} available slots for {service_type_name}. Earliest: {earliest.slot_date.strftime('%A, %B %d')} at {earliest.slot_time} with {earliest.provider_name}."
        
        return AvailableSlotsResponse(
            slots=limited_slots,
            total_found=total_found,
            filters_applied=_build_filters_applied(request),
            message=message,
            service_type_id=matched_service_type["service_type_id"],
            service_type_name=service_type_name,
            service_duration_minutes=duration_minutes,
        )


def _get_time_bounds(
    time_of_day: Optional[TimeOfDay],
    min_time: Optional[time_type],
    max_time: Optional[time_type],
) -> tuple[time_type, time_type]:
    """
    Get time bounds based on time_of_day or explicit min/max times.
    
    Returns (min_time, max_time) tuple.
    """
    # Default to full day
    default_min = time_type(6, 0)   # 06:00
    default_max = time_type(21, 0)  # 21:00
    
    # If explicit times provided, use them
    if min_time and max_time:
        return (min_time, max_time)
    
    # Apply time_of_day presets
    if time_of_day:
        if time_of_day == TimeOfDay.MORNING:
            preset_min = time_type(6, 0)
            preset_max = time_type(12, 0)
        elif time_of_day == TimeOfDay.AFTERNOON:
            preset_min = time_type(12, 0)
            preset_max = time_type(17, 0)
        elif time_of_day == TimeOfDay.EVENING:
            preset_min = time_type(17, 0)
            preset_max = time_type(21, 0)
        else:  # ANY
            preset_min = default_min
            preset_max = default_max
        
        # Allow explicit overrides of presets
        return (
            min_time or preset_min,
            max_time or preset_max,
        )
    
    # Use explicit times or defaults
    return (
        min_time or default_min,
        max_time or default_max,
    )


def _generate_time_slots(
    working_start: str,
    working_end: str,
    min_time: time_type,
    max_time: time_type,
    blocked_times: List[dict],
    booked_slots: set,
    provider_id: str,
    slot_date: date,
) -> List[str]:
    """
    Generate available 30-minute time slots for a provider on a specific date.
    
    DEPRECATED: Use _generate_duration_aware_slots for proper overlap checking.
    
    Excludes:
    - Times outside working hours
    - Times outside min_time/max_time bounds
    - Blocked times
    - Already booked slots
    - Past times (if today)
    """
    slots = []
    
    # Parse working hours (strip seconds if present)
    work_start = time_type.fromisoformat(working_start.split(":")[0] + ":" + working_start.split(":")[1])
    work_end = time_type.fromisoformat(working_end.split(":")[0] + ":" + working_end.split(":")[1])
    
    # Ensure all time objects are timezone-naive for comparison
    # Strip timezone info if present (Pydantic may add it)
    if min_time.tzinfo is not None:
        min_time = min_time.replace(tzinfo=None)
    if max_time.tzinfo is not None:
        max_time = max_time.replace(tzinfo=None)
    
    # Determine effective time bounds
    effective_start = max(work_start, min_time)
    effective_end = min(work_end, max_time)
    
    if effective_start >= effective_end:
        return []  # No valid time range
    
    # Build set of blocked time ranges
    blocked_ranges = []
    for block in blocked_times:
        block_start = block["start_time"]
        block_end = block["end_time"]
        if isinstance(block_start, str):
            block_start = time_type.fromisoformat(block_start)
        if isinstance(block_end, str):
            block_end = time_type.fromisoformat(block_end)
        # Ensure timezone-naive for comparison
        if hasattr(block_start, 'tzinfo') and block_start.tzinfo is not None:
            block_start = block_start.replace(tzinfo=None)
        if hasattr(block_end, 'tzinfo') and block_end.tzinfo is not None:
            block_end = block_end.replace(tzinfo=None)
        blocked_ranges.append((block_start, block_end))
    
    # Get current time if checking today (timezone-naive)
    now = datetime.now()
    is_today = slot_date == date.today()
    current_time = now.time().replace(tzinfo=None) if is_today else None
    
    # Generate slots
    current_hour = effective_start.hour
    current_min = effective_start.minute
    
    while True:
        slot_time = time_type(current_hour, current_min)
        
        if slot_time >= effective_end:
            break
        
        slot_str = f"{current_hour:02d}:{current_min:02d}"
        
        # Check if slot is valid
        is_valid = True
        
        # Skip past times
        if is_today and current_time and slot_time <= current_time:
            is_valid = False
        
        # Skip blocked times
        for block_start, block_end in blocked_ranges:
            if block_start <= slot_time < block_end:
                is_valid = False
                break
        
        # Skip already booked slots
        date_str = slot_date.isoformat()
        if (provider_id, date_str, slot_str) in booked_slots:
            is_valid = False
        
        if is_valid:
            slots.append(slot_str)
        
        # Advance by 30 minutes
        current_min += 30
        if current_min >= 60:
            current_min = 0
            current_hour += 1
    
    return slots


def _generate_duration_aware_slots(
    working_start: str,
    working_end: str,
    min_time: time_type,
    max_time: time_type,
    duration_minutes: int,
    existing_appointments: List[tuple],  # List of (start_time, end_time) tuples
    blocked_times: List[dict],
    slot_date: date,
    min_booking_datetime: datetime,
) -> List[str]:
    """
    Generate available time slots that account for service duration.
    
    For each potential slot, checks if the ENTIRE duration block is free by:
    1. Checking the slot ends before working hours end
    2. Checking for overlaps with existing appointments (using THEIR durations)
    3. Checking for overlaps with blocked times
    4. Ensuring the slot is after min_booking_datetime (min_notice_hours)
    
    Args:
        working_start: Provider's working hours start (HH:MM)
        working_end: Provider's working hours end (HH:MM)
        min_time: Minimum time to consider
        max_time: Maximum time to consider
        duration_minutes: Duration of the service being booked
        existing_appointments: List of (start_time, end_time) tuples for existing appointments
        blocked_times: List of blocked schedule dicts
        slot_date: Date to check
        min_booking_datetime: Minimum datetime for booking (based on min_notice_hours)
    
    Returns:
        List of available slot times in HH:MM format
    """
    slots = []
    
    # Parse working hours
    work_start = time_type.fromisoformat(working_start.split(":")[0] + ":" + working_start.split(":")[1])
    work_end = time_type.fromisoformat(working_end.split(":")[0] + ":" + working_end.split(":")[1])
    
    # Ensure timezone-naive for comparison
    if min_time.tzinfo is not None:
        min_time = min_time.replace(tzinfo=None)
    if max_time.tzinfo is not None:
        max_time = max_time.replace(tzinfo=None)
    
    # Determine effective time bounds
    effective_start = max(work_start, min_time)
    effective_end = min(work_end, max_time)
    
    if effective_start >= effective_end:
        return []
    
    # Build blocked time ranges
    blocked_ranges = []
    for block in blocked_times:
        block_start = block["start_time"]
        block_end = block["end_time"]
        if isinstance(block_start, str):
            block_start = time_type.fromisoformat(block_start)
        if isinstance(block_end, str):
            block_end = time_type.fromisoformat(block_end)
        if hasattr(block_start, 'tzinfo') and block_start.tzinfo is not None:
            block_start = block_start.replace(tzinfo=None)
        if hasattr(block_end, 'tzinfo') and block_end.tzinfo is not None:
            block_end = block_end.replace(tzinfo=None)
        blocked_ranges.append((block_start, block_end))
    
    # Normalize existing appointments to timezone-naive
    normalized_appointments = []
    for apt_start, apt_end in existing_appointments:
        if hasattr(apt_start, 'tzinfo') and apt_start.tzinfo is not None:
            apt_start = apt_start.replace(tzinfo=None)
        if hasattr(apt_end, 'tzinfo') and apt_end.tzinfo is not None:
            apt_end = apt_end.replace(tzinfo=None)
        normalized_appointments.append((apt_start, apt_end))
    
    # Generate slots in 30-minute increments
    current_hour = effective_start.hour
    current_min = effective_start.minute
    
    while True:
        slot_start = time_type(current_hour, current_min)
        
        if slot_start >= effective_end:
            break
        
        # Calculate slot end time based on service duration
        slot_start_dt = datetime.combine(slot_date, slot_start)
        slot_end_dt = slot_start_dt + timedelta(minutes=duration_minutes)
        slot_end = slot_end_dt.time()
        
        slot_str = f"{current_hour:02d}:{current_min:02d}"
        is_valid = True
        
        # CHECK 1: Slot end must be within working hours
        if slot_end > work_end:
            is_valid = False
        
        # CHECK 2: Slot end must be within max_time filter
        if is_valid and slot_end > max_time:
            is_valid = False
        
        # CHECK 3: Slot must be after min_booking_datetime (min_notice_hours)
        if is_valid and slot_start_dt < min_booking_datetime:
            is_valid = False
        
        # CHECK 4: Overlap with existing appointments
        # Overlap exists if: slot_start < apt_end AND slot_end > apt_start
        if is_valid:
            for apt_start, apt_end in normalized_appointments:
                if slot_start < apt_end and slot_end > apt_start:
                    is_valid = False
                    break
        
        # CHECK 5: Overlap with blocked times
        if is_valid:
            for block_start, block_end in blocked_ranges:
                if slot_start < block_end and slot_end > block_start:
                    is_valid = False
                    break
        
        if is_valid:
            slots.append(slot_str)
        
        # Advance by 30 minutes
        current_min += 30
        if current_min >= 60:
            current_min = 0
            current_hour += 1
    
    return slots


def _build_filters_applied(request: AvailableSlotsRequest) -> dict:
    """Build a dict of filters that were applied for the response."""
    filters = {}
    
    filters["location_id"] = str(request.location_id)
    if request.provider_id:
        filters["provider_id"] = str(request.provider_id)
    if request.service_type:
        filters["service_type"] = request.service_type
    if request.specific_date:
        filters["specific_date"] = request.specific_date.isoformat()
    else:
        if request.start_date:
            filters["start_date"] = request.start_date.isoformat()
        if request.end_date:
            filters["end_date"] = request.end_date.isoformat()
    if request.time_of_day:
        filters["time_of_day"] = request.time_of_day.value
    if request.min_time:
        filters["min_time"] = request.min_time.isoformat()
    if request.max_time:
        filters["max_time"] = request.max_time.isoformat()
    
    return filters


# =============================================================================
# REGULAR ENDPOINTS - For authenticated users
# =============================================================================

@router.get("", response_model=list[Provider])
async def list_providers(
    search: Optional[str] = Query(None, description="Search by provider name (case-insensitive)"),
    service_type_id: Optional[UUID] = Query(None, description="Filter by service type ID"),
    location_id: Optional[UUID] = Query(None, description="Filter by location ID"),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("provider:read")),
):
    """
    List providers for the current organization with optional search and filters.
    
    **Search & Filter Options:**
    - `search`: Search by provider name (case-insensitive substring match)
    - `service_type_id`: Filter providers who offer a specific service type
    
    Response includes expanded service_types with name, duration, and color.
    
    **Caching:** Results are cached for 5 minutes (non-filtered queries only).
    Cache is invalidated on create/update/delete.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    
    # Build cache key based on filters
    cache_suffix = "list"
    if search:
        cache_suffix += f":q{search.lower()}"
    if service_type_id:
        cache_suffix += f":st{service_type_id}"
    cache_key = entity_cache_key(
        "providers",
        org_id,
        suffix=cache_suffix,
        location_id=str(location_id) if location_id else None,
    )
    
    # Try cache first (only for non-filtered queries)
    if not search and not service_type_id:
        cached_data = await _cache.get(cache_key)
        if cached_data is not None:
            logger.debug(f"Cache hit: providers list for org {org_id}")
            return cached_data

    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(
            user,
            client,
            str(location_id) if location_id else None,
        )
        filters = {"organization_id": user.organization_id, **location_filters}
        providers = await client.select(
            "providers",
            filters=filters,
            order="created_at.desc",
        )
        
        # Apply search filter (by name)
        # Use `or ""` to handle None values (not just missing keys)
        if search:
            search_lower = search.lower()
            providers = [
                p for p in providers
                if search_lower in (p.get("name") or "").lower()
            ]
        
        # Apply service_type_id filter
        if service_type_id:
            service_type_id_str = str(service_type_id)
            providers = [
                p for p in providers
                if service_type_id_str in [str(st_id) for st_id in (p.get("service_type_ids") or [])]
            ]
        
        # Fetch service types for enrichment (with location_id if filtering by location)
        location_id_str = str(location_id) if location_id else None
        service_types_map = await _fetch_service_types_map(client, org_id, location_id=location_id_str)

    # Enrich providers with service type details
    result = [
        await _enrich_provider_with_service_types(provider, service_types_map)
        for provider in providers
    ]
    
    # Cache the result (only for non-filtered queries)
    if not search and not service_type_id:
        await _cache.set(cache_key, result, CACHE_TTL["providers"])
    
    return result


@router.post("", response_model=Provider, status_code=status.HTTP_201_CREATED)
async def create_provider(
    data: ProviderCreate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("provider:write")),
):
    """
    Create a new provider.
    
    service_type_ids must be valid UUIDs from the service_types table.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)

    async with get_user_scoped_client(user.access_token) as client:
        await ensure_location_access(user, client, str(data.location_id))
        # Validate service_type_ids belong to the organization
        await _validate_service_type_ids(client, org_id, data.service_type_ids)
        
        # Prepare insert data
        insert_data = {
            "organization_id": user.organization_id,
            "name": data.name,
            "service_type_ids": [str(id) for id in data.service_type_ids],
            "working_hours": data.working_hours,
            "location_id": str(data.location_id),
        }
        
        providers = await client.insert("providers", insert_data)

        if not providers:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create provider",
            )

        provider_id = providers[0]["provider_id"]
        
        # Create dentist account if requested
        profile_id = None
        if data.create_dentist_account and data.dentist_email:
            try:
                # Create Supabase user
                async with httpx.AsyncClient() as http_client:
                    signup_url = f"{settings.supabase_url}/auth/v1/admin/users"
                    headers = {
                        "apikey": settings.supabase_service_role_key,
                        "Authorization": f"Bearer {settings.supabase_service_role_key}",
                        "Content-Type": "application/json",
                    }
                    # Generate temporary password (user will need to reset)
                    import secrets
                    temp_password = secrets.token_urlsafe(16)
                    
                    payload = {
                        "email": data.dentist_email,
                        "password": temp_password,
                        "email_confirm": True,  # Auto-confirm email
                        "user_metadata": {
                            "full_name": data.dentist_full_name or data.name,
                            "provider_id": str(provider_id),
                        },
                    }
                    
                    response = await http_client.post(signup_url, headers=headers, json=payload)
                    
                    if response.status_code == 200:
                        auth_user = response.json()
                        dentist_user_id = auth_user["id"]
                        
                        # Create profile with bidirectional link
                        async with get_admin_scoped_client() as admin_client:
                            profile_data = {
                                "id": dentist_user_id,
                                "organization_id": user.organization_id,
                                "role": "dentist",
                                "full_name": data.dentist_full_name or data.name,
                                "email": data.dentist_email,
                                "provider_id": str(provider_id),
                                "default_location_id": str(data.location_id),
                            }
                            
                            await admin_client.insert("profiles", profile_data)
                            
                            # Update provider with profile_id
                            await admin_client.update(
                                "providers",
                                {"provider_id": str(provider_id)},
                                {"profile_id": dentist_user_id},
                            )
                            
                            profile_id = dentist_user_id
                            
                            logger.info(f"Created dentist account for provider {provider_id}: {dentist_user_id}")
                            
                            # TODO: Send invite email with password reset link
                            # For now, log the temp password (remove in production!)
                            logger.warning(f"[DEV] Dentist temp password for {data.dentist_email}: {temp_password}")
                    else:
                        logger.error(f"Failed to create dentist account: {response.text}")
            except Exception as e:
                logger.error(f"Error creating dentist account: {e}")
                # Don't fail provider creation if dentist account creation fails
        
        log_audit(
            user,
            "/providers",
            "create",
            "provider",
            str(provider_id),
            {
                "created_dentist_account": data.create_dentist_account,
                "profile_id": str(profile_id) if profile_id else None,
            },
        )

        # Invalidate cache
        await invalidate_providers_cache(org_id)

        # Fetch service types for enrichment (with location_id)
        location_id_str = str(data.location_id) if data.location_id else None
        service_types_map = await _fetch_service_types_map(client, org_id, location_id=location_id_str)

    # Enrich provider with service type details
    result = await _enrich_provider_with_service_types(providers[0], service_types_map)

    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="provider_created",
        data={
            "provider_id": str(provider_id),
            "name": result.name,
            "service_type_ids": [str(id) for id in result.service_type_ids],
            "service_types": [st.model_dump() for st in result.service_types],
            "working_hours": result.working_hours,
            "location_id": str(result.location_id),
        },
        entity_type="provider",
        entity_id=str(provider_id),
        location_id=str(result.location_id),
        broadcast_scope="location",
    )

    return result


@router.patch("/{provider_id}", response_model=Provider)
async def update_provider(
    provider_id: UUID,
    data: ProviderUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("provider:write")),
):
    """
    Update a provider.
    
    service_type_ids must be valid UUIDs from the service_types table.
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

    async with get_user_scoped_client(user.access_token) as client:
        if "location_id" in update_data and update_data["location_id"]:
            await ensure_location_access(user, client, str(update_data["location_id"]))
        # Validate service_type_ids if being updated
        if "service_type_ids" in update_data and update_data["service_type_ids"]:
            await _validate_service_type_ids(client, org_id, update_data["service_type_ids"])
            # Convert UUIDs to strings for DB
            update_data["service_type_ids"] = [str(id) for id in update_data["service_type_ids"]]
        
        providers = await client.update(
            "providers",
            {"provider_id": str(provider_id), "organization_id": user.organization_id},
            update_data,
        )

        if not providers:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found"
            )

        log_audit(
            user,
            f"/providers/{provider_id}",
            "update",
            "provider",
            str(provider_id),
            {"updated_fields": list(update_data.keys())},
        )

        # Invalidate cache
        await invalidate_providers_cache(org_id, str(provider_id))

        # Fetch service types for enrichment (with location_id from provider or update)
        provider_location_id = providers[0].get("location_id") or (update_data.get("location_id") if "location_id" in update_data else None)
        location_id_str = str(provider_location_id) if provider_location_id else None
        service_types_map = await _fetch_service_types_map(client, org_id, location_id=location_id_str)

    # Enrich provider with service type details
    result = await _enrich_provider_with_service_types(providers[0], service_types_map)

    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="provider_updated",
        data={
            "provider_id": str(provider_id),
            "name": result.name,
            "service_type_ids": [str(id) for id in result.service_type_ids],
            "service_types": [st.model_dump() for st in result.service_types],
            "working_hours": result.working_hours,
            "changes": list(update_data.keys()),
            "location_id": str(result.location_id),
        },
        entity_type="provider",
        entity_id=str(provider_id),
        location_id=str(result.location_id),
        broadcast_scope="location",
    )

    return result


@router.get("/{provider_id}/schedule", response_model=ProviderScheduleResponse)
async def get_provider_schedule(
    provider_id: UUID,
    start_date: date = Query(..., description="Start date for schedule range"),
    end_date: date = Query(..., description="End date for schedule range"),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("provider:schedule:read")),
):
    """
    Get provider schedule for a date range.
    
    Returns schedule blocks and calculated availability.
    When no schedule exists for a day, defaults to provider's working_hours.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    if end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_date must be after start_date",
        )
    
    # Limit date range to prevent excessive queries
    max_days = 90
    if (end_date - start_date).days > max_days:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Date range cannot exceed {max_days} days",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        # Get provider info
        providers = await client.select(
            "providers",
            filters={"provider_id": str(provider_id), "organization_id": user.organization_id},
            limit=1,
        )
        
        if not providers:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Provider not found",
            )
        
        provider = providers[0]
        provider_name = provider["name"]
        working_hours = provider.get("working_hours", {})
        
        # Get all schedule blocks for the date range
        all_blocks = await client.select(
            "provider_schedules",
            filters={
                "provider_id": str(provider_id),
                "organization_id": user.organization_id,
            },
            order="schedule_date.asc,start_time.asc",
        )
        
        # Filter blocks by date range
        blocks_in_range = [
            b for b in all_blocks
            if start_date <= date.fromisoformat(b["schedule_date"]) <= end_date
        ]
        
        # Group blocks by date
        blocks_by_date = {}
        for block in blocks_in_range:
            block_date = date.fromisoformat(block["schedule_date"])
            if block_date not in blocks_by_date:
                blocks_by_date[block_date] = []
            blocks_by_date[block_date].append(ProviderScheduleBlock(**block))
        
        # Build response for each day in range
        days = []
        current_date = start_date
        
        while current_date <= end_date:
            day_name = current_date.strftime("%A").lower()
            day_blocks = blocks_by_date.get(current_date, [])
            
            # Get working hours for this day
            day_working_hours = working_hours.get(day_name, {})
            working_start = day_working_hours.get("start")
            working_end = day_working_hours.get("end")
            
            # Calculate available slots
            available_slots = []
            if working_start and working_end:
                available_slots = _calculate_available_slots(
                    working_start, working_end, day_blocks
                )
            
            days.append(ProviderScheduleDayResponse(
                schedule_date=current_date,
                working_hours_start=working_start,
                working_hours_end=working_end,
                blocks=day_blocks,
                available_slots=available_slots,
            ))
            
            current_date += timedelta(days=1)
        
        return ProviderScheduleResponse(
            provider_id=provider_id,
            provider_name=provider_name,
            start_date=start_date,
            end_date=end_date,
            days=days,
        )


def _calculate_available_slots(
    working_start: str,
    working_end: str,
    blocks: List[ProviderScheduleBlock],
) -> List[str]:
    """
    Calculate available time slots accounting for blocked times.
    Returns list of time strings like ["09:00", "09:30", "10:00", ...]
    """
    # Parse working hours
    start_hour, start_min = map(int, working_start.split(":"))
    end_hour, end_min = map(int, working_end.split(":"))
    
    # Generate all 30-minute slots in working hours
    slots = []
    current_hour = start_hour
    current_min = start_min
    
    while (current_hour < end_hour) or (current_hour == end_hour and current_min < end_min):
        slot_time = f"{current_hour:02d}:{current_min:02d}"
        slots.append(slot_time)
        
        # Add 30 minutes
        current_min += 30
        if current_min >= 60:
            current_min = 0
            current_hour += 1
    
    # Remove slots that overlap with blocked times
    blocked_slots = set()
    for block in blocks:
        if block.is_blocked:
            block_start = block.start_time
            block_end = block.end_time
            
            # Find all slots that overlap with this block
            for slot in slots:
                slot_time = time_type.fromisoformat(slot)
                # Check if slot overlaps with block
                if block_start <= slot_time < block_end:
                    blocked_slots.add(slot)
    
    # Return available slots
    return [slot for slot in slots if slot not in blocked_slots]


@router.post("/{provider_id}/schedule/block", response_model=ProviderScheduleBlock, status_code=status.HTTP_201_CREATED)
async def create_schedule_block(
    provider_id: UUID,
    data: ProviderScheduleBlockCreate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("provider:schedule:write")),
):
    """
    Create a schedule block (block or unblock time) for a provider.
    
    Use is_blocked=true to block time (lunch, out of office, etc.)
    Use is_blocked=false to explicitly mark time as available (overrides working_hours).
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    # Validate time range
    if data.end_time <= data.start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_time must be after start_time",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        # Verify provider exists and belongs to organization
        providers = await client.select(
            "providers",
            filters={"provider_id": str(provider_id), "organization_id": user.organization_id},
            limit=1,
        )
        
        if not providers:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Provider not found",
            )
        
        # Check for overlapping blocks (if blocking)
        if data.is_blocked:
            existing_blocks = await client.select(
                "provider_schedules",
                filters={
                    "provider_id": str(provider_id),
                    "schedule_date": data.schedule_date.isoformat(),
                    "is_blocked": True,
                },
            )
            
            # Check for overlaps (simplified check - PostgreSQL constraint will also enforce)
            for block in existing_blocks:
                existing_start = time_type.fromisoformat(block["start_time"])
                existing_end = time_type.fromisoformat(block["end_time"])
                
                if not (data.end_time <= existing_start or data.start_time >= existing_end):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Time slot overlaps with existing block: {existing_start} - {existing_end}",
                    )
        
        # Create schedule block
        schedule_data = {
            "provider_id": str(provider_id),
            "organization_id": user.organization_id,
            "schedule_date": data.schedule_date.isoformat(),
            "start_time": data.start_time.isoformat(),
            "end_time": data.end_time.isoformat(),
            "is_blocked": data.is_blocked,
        }
        
        if data.reason:
            schedule_data["reason"] = data.reason
        
        blocks = await client.insert("provider_schedules", schedule_data)
        
        if not blocks:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create schedule block",
            )
        
        block = blocks[0]
        log_audit(user, f"/providers/{provider_id}/schedule/block", "create", "provider_schedule", str(block["schedule_id"]))
        
        # Broadcast WebSocket event
        await ws_manager.broadcast_event(
            str(user.organization_id),
            "provider_schedule_created",
            {
                "schedule_id": str(block["schedule_id"]),
                "provider_id": str(provider_id),
                "schedule_date": data.schedule_date.isoformat(),
            },
            entity_type="provider_schedule",
            entity_id=str(block["schedule_id"]),
        )
        
        return ProviderScheduleBlock(**block)


@router.patch("/{provider_id}/schedule/{schedule_id}", response_model=ProviderScheduleBlock)
async def update_schedule_block(
    provider_id: UUID,
    schedule_id: UUID,
    data: ProviderScheduleBlockUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("provider:schedule:write")),
):
    """Update a schedule block."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        # Verify schedule exists and belongs to provider/organization
        schedules = await client.select(
            "provider_schedules",
            filters={
                "schedule_id": str(schedule_id),
                "provider_id": str(provider_id),
                "organization_id": user.organization_id,
            },
            limit=1,
        )
        
        if not schedules:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Schedule block not found",
            )
        
        # Build update data
        update_data = {}
        if data.start_time is not None:
            update_data["start_time"] = data.start_time.isoformat()
        if data.end_time is not None:
            update_data["end_time"] = data.end_time.isoformat()
        if data.is_blocked is not None:
            update_data["is_blocked"] = data.is_blocked
        if data.reason is not None:
            update_data["reason"] = data.reason
        
        if not update_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields to update",
            )
        
        # Validate time range if both times are being updated
        if "start_time" in update_data and "end_time" in update_data:
            if data.end_time <= data.start_time:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="end_time must be after start_time",
                )
        
        # Update schedule block
        updated = await client.update(
            "provider_schedules",
            {"schedule_id": str(schedule_id)},
            update_data,
        )
        
        if not updated:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update schedule block",
            )
        
        log_audit(user, f"/providers/{provider_id}/schedule/{schedule_id}", "update", "provider_schedule", str(schedule_id))
        
        # Broadcast WebSocket event
        await ws_manager.broadcast_event(
            str(user.organization_id),
            "provider_schedule_updated",
            {
                "schedule_id": str(schedule_id),
                "provider_id": str(provider_id),
            },
            entity_type="provider_schedule",
            entity_id=str(schedule_id),
        )
        
        return ProviderScheduleBlock(**updated[0])


@router.delete("/{provider_id}/schedule/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule_block(
    provider_id: UUID,
    schedule_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("provider:schedule:write")),
):
    """Delete a schedule block (unblock time)."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        # Verify schedule exists and belongs to provider/organization
        schedules = await client.select(
            "provider_schedules",
            filters={
                "schedule_id": str(schedule_id),
                "provider_id": str(provider_id),
                "organization_id": user.organization_id,
            },
            limit=1,
        )
        
        if not schedules:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Schedule block not found",
            )
        
        # Delete schedule block
        await client.delete(
            "provider_schedules",
            {"schedule_id": str(schedule_id)},
        )
        
        log_audit(user, f"/providers/{provider_id}/schedule/{schedule_id}", "delete", "provider_schedule", str(schedule_id))
        
        # Broadcast WebSocket event
        await ws_manager.broadcast_event(
            str(user.organization_id),
            "provider_schedule_deleted",
            {
                "schedule_id": str(schedule_id),
                "provider_id": str(provider_id),
            },
            entity_type="provider_schedule",
            entity_id=str(schedule_id),
        )
        
        return None


@router.delete("/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_provider(
    provider_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("provider:delete")),
):
    """Delete a provider."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        # Check if provider exists
        providers = await client.select(
            "providers",
            filters={"provider_id": str(provider_id), "organization_id": user.organization_id},
        )

        if not providers:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found"
            )

        # Delete provider
        await client.delete(
            "providers",
            {"provider_id": str(provider_id), "organization_id": user.organization_id},
        )

    log_audit(user, f"/providers/{provider_id}", "delete", "provider", str(provider_id))

    # Invalidate cache
    await invalidate_providers_cache(str(user.organization_id), str(provider_id))

    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=str(user.organization_id),
        event_type="provider_deleted",
        data={
            "provider_id": str(provider_id),
        },
        entity_type="provider",
        entity_id=str(provider_id),
    )

    return None

