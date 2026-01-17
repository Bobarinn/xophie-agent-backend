"""Analytics routes."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from datetime import datetime, date
from uuid import UUID
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.location_access import build_location_filters
from app.schemas.analytics import (
    DashboardResponse,
    DashboardMetrics,
    MetricValue,
    AppointmentSummary,
    OrganizationAnalyticsResponse,
    LocationMetrics,
)
from app.supabase.client import get_user_scoped_client
from app.utils.time_periods import TimePeriod, get_time_period_range, get_previous_period_range, calculate_percent_change
from app.utils.cache import cached

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analytics", tags=["analytics"])

# Cache TTL: 5 minutes for analytics data
CACHE_TTL_SECONDS = 300


async def _get_calls_count(
    client,
    organization_id: str,
    start_datetime: datetime,
    end_datetime: datetime,
    location_filters: dict | None = None,
) -> int:
    """Get count of calls in the given time range."""
    # Query calls where started_at is within range
    # Using ISO format for datetime comparison
    filters = {"organization_id": organization_id}
    if location_filters:
        filters.update(location_filters)
    all_calls = await client.select(
        "calls",
        filters=filters,
        order="started_at.desc",
    )
    
    # Filter calls in range (PostgREST date filtering can be tricky, so filter in Python)
    count = 0
    for call in all_calls:
        started_at_str = call.get("started_at")
        if not started_at_str:
            continue
        
        try:
            # Parse datetime (handle both with and without timezone)
            if isinstance(started_at_str, str):
                started_at_str = started_at_str.replace("Z", "+00:00")
                call_datetime = datetime.fromisoformat(started_at_str)
                # Remove timezone for comparison
                if call_datetime.tzinfo:
                    call_datetime = call_datetime.replace(tzinfo=None)
            else:
                call_datetime = started_at_str
            
            if start_datetime <= call_datetime <= end_datetime:
                count += 1
        except Exception as e:
            logger.warning(f"Error parsing call started_at: {e}")
            continue
    
    return count


async def _get_appointments_count(
    client,
    organization_id: str,
    start_datetime: datetime,
    end_datetime: datetime,
    location_filters: dict | None = None,
) -> int:
    """Get count of appointments created in the given time range."""
    filters = {"organization_id": organization_id}
    if location_filters:
        filters.update(location_filters)
    all_appointments = await client.select(
        "appointments",
        filters=filters,
        order="created_at.desc",
    )
    
    # Filter appointments created in range
    count = 0
    for apt in all_appointments:
        created_at_str = apt.get("created_at")
        if not created_at_str:
            continue
        
        try:
            if isinstance(created_at_str, str):
                created_at_str = created_at_str.replace("Z", "+00:00")
                apt_datetime = datetime.fromisoformat(created_at_str)
                if apt_datetime.tzinfo:
                    apt_datetime = apt_datetime.replace(tzinfo=None)
            else:
                apt_datetime = created_at_str
            
            if start_datetime <= apt_datetime <= end_datetime:
                count += 1
        except Exception as e:
            logger.warning(f"Error parsing appointment created_at: {e}")
            continue
    
    return count


async def _get_average_call_duration(
    client,
    organization_id: str,
    start_datetime: datetime,
    end_datetime: datetime,
    location_filters: dict | None = None,
) -> float:
    """Get average call duration in seconds for calls in the given time range."""
    filters = {"organization_id": organization_id}
    if location_filters:
        filters.update(location_filters)
    all_calls = await client.select(
        "calls",
        filters=filters,
        order="started_at.desc",
    )
    
    # Filter calls in range and calculate average duration
    durations = []
    for call in all_calls:
        started_at_str = call.get("started_at")
        if not started_at_str:
            continue
        
        try:
            if isinstance(started_at_str, str):
                started_at_str = started_at_str.replace("Z", "+00:00")
                call_datetime = datetime.fromisoformat(started_at_str)
                if call_datetime.tzinfo:
                    call_datetime = call_datetime.replace(tzinfo=None)
            else:
                call_datetime = started_at_str
            
            if start_datetime <= call_datetime <= end_datetime:
                # Get duration_seconds if available, otherwise calculate from started_at and ended_at
                duration_seconds = call.get("duration_seconds")
                if duration_seconds is None:
                    ended_at_str = call.get("ended_at")
                    if ended_at_str:
                        try:
                            if isinstance(ended_at_str, str):
                                ended_at_str = ended_at_str.replace("Z", "+00:00")
                                ended_datetime = datetime.fromisoformat(ended_at_str)
                                if ended_datetime.tzinfo:
                                    ended_datetime = ended_datetime.replace(tzinfo=None)
                            else:
                                ended_datetime = ended_at_str
                            
                            duration_seconds = (ended_datetime - call_datetime).total_seconds()
                        except Exception:
                            continue
                
                if duration_seconds is not None and duration_seconds > 0:
                    durations.append(duration_seconds)
        except Exception as e:
            logger.warning(f"Error processing call duration: {e}")
            continue
    
    if not durations:
        return 0.0
    
    return sum(durations) / len(durations)


@cached(ttl_seconds=CACHE_TTL_SECONDS)
async def _get_metrics_for_period(
    client,
    organization_id: str,
    period: TimePeriod,
    location_filters: dict | None = None,
) -> tuple[int, int, float]:
    """
    Get metrics for a specific period (cached).
    
    Returns:
        Tuple of (calls_count, appointments_count, average_duration_seconds)
    """
    start_datetime, end_datetime = get_time_period_range(period)
    
    calls_count = await _get_calls_count(client, organization_id, start_datetime, end_datetime, location_filters)
    appointments_count = await _get_appointments_count(client, organization_id, start_datetime, end_datetime, location_filters)
    average_duration = await _get_average_call_duration(client, organization_id, start_datetime, end_datetime, location_filters)
    
    return calls_count, appointments_count, average_duration


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard_analytics(
    period: str = "today",
    location_id: str | None = None,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:read")),
):
    """
    Get dashboard metrics and latest appointments.
    
    Returns:
        - Three metrics with percent change from previous period:
          * Number of calls
          * Number of appointments
          * Average call duration (in seconds)
        - Latest 5 active appointments (not cancelled, appointment_date >= today)
    
    Query Parameters:
        - period: Time period for metrics (default: "today")
          Options: today, yesterday, this_month, last_month, last_3_months, last_6_months, last_12_months
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    # Validate and parse time period
    try:
        time_period = TimePeriod(period.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid period: {period}. Valid options: {[p.value for p in TimePeriod]}"
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(user, client, location_id)
        # Get metrics for current period (cached)
        current_calls, current_appointments, current_avg_duration = await _get_metrics_for_period(
            client,
            str(user.organization_id),
            time_period,
            location_filters,
        )
        
        # Get metrics for previous period (cached)
        prev_start, prev_end = get_previous_period_range(time_period)
        prev_calls = await _get_calls_count(client, str(user.organization_id), prev_start, prev_end, location_filters)
        prev_appointments = await _get_appointments_count(client, str(user.organization_id), prev_start, prev_end, location_filters)
        prev_avg_duration = await _get_average_call_duration(client, str(user.organization_id), prev_start, prev_end, location_filters)
        
        # Calculate percent changes
        calls_change = calculate_percent_change(current_calls, prev_calls)
        appointments_change = calculate_percent_change(current_appointments, prev_appointments)
        duration_change = calculate_percent_change(current_avg_duration, prev_avg_duration)
        
        # Build metrics
        metrics = DashboardMetrics(
            number_of_calls=MetricValue(value=current_calls, percent_change=calls_change),
            number_of_appointments=MetricValue(value=current_appointments, percent_change=appointments_change),
            average_call_duration=MetricValue(value=round(current_avg_duration, 2), percent_change=duration_change),
        )
        
        # Get latest 5 active appointments (not cancelled, appointment_date >= today)
        today = date.today()
        all_appointments = await client.select(
            "appointments",
            filters={"organization_id": str(user.organization_id), **location_filters},
            order="created_at.desc",
        )
        
        # Filter: status != 'cancelled' and appointment_date >= today
        active_appointments = []
        for apt in all_appointments:
            if apt.get("status") == "cancelled":
                continue
            
            appointment_date_str = apt.get("appointment_date")
            if appointment_date_str:
                try:
                    if isinstance(appointment_date_str, str):
                        appointment_date_obj = date.fromisoformat(appointment_date_str)
                    else:
                        appointment_date_obj = appointment_date_str
                    
                    if appointment_date_obj >= today:
                        active_appointments.append(apt)
                except Exception:
                    continue
        
        # Limit to 5 most recent
        active_appointments = active_appointments[:5]
        
        # Get patient and provider names
        patient_ids = {str(apt["patient_id"]) for apt in active_appointments if apt.get("patient_id")}
        provider_ids = {str(apt["provider_id"]) for apt in active_appointments if apt.get("provider_id")}
        
        patients_map = {}
        if patient_ids:
            patients = await client.select(
                "patients",
                filters={"patient_id": list(patient_ids)},
            )
            patients_map = {str(p["patient_id"]): p.get("full_name", "Unknown") for p in patients}
        
        providers_map = {}
        if provider_ids:
            providers = await client.select(
                "providers",
                filters={"provider_id": list(provider_ids)},
            )
            providers_map = {str(p["provider_id"]): p.get("name", "Unknown") for p in providers}
        
        # Build latest appointments list
        latest_appointments = []
        for apt in active_appointments:
            appointment_date_str = apt.get("appointment_date")
            appointment_date_obj = date.today()
            if appointment_date_str:
                try:
                    if isinstance(appointment_date_str, str):
                        appointment_date_obj = date.fromisoformat(appointment_date_str)
                    else:
                        appointment_date_obj = appointment_date_str
                except Exception:
                    pass
            
            appointment_time_str = str(apt.get("appointment_time", ""))
            created_at_str = apt.get("created_at", "")
            created_at = datetime.utcnow()
            if created_at_str:
                try:
                    if isinstance(created_at_str, str):
                        created_at_str = created_at_str.replace("Z", "+00:00")
                        created_at = datetime.fromisoformat(created_at_str)
                        if created_at.tzinfo:
                            created_at = created_at.replace(tzinfo=None)
                    else:
                        created_at = created_at_str
                except Exception:
                    pass
            
            latest_appointments.append(
                AppointmentSummary(
                    appointment_id=UUID(apt["appointment_id"]),
                    location_id=UUID(apt["location_id"]),
                    patient_name=patients_map.get(str(apt.get("patient_id", "")), "Unknown Patient"),
                    provider_name=providers_map.get(str(apt.get("provider_id", "")), "Unknown Provider"),
                    appointment_date=appointment_date_obj,
                    appointment_time=appointment_time_str,
                    status=apt.get("status", "scheduled"),
                    created_at=created_at,
                )
            )
    
    return DashboardResponse(
        metrics=metrics,
        latest_appointments=latest_appointments,
    )


@router.get("/organization", response_model=OrganizationAnalyticsResponse)
async def get_organization_analytics(
    period: str = "today",
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("analytics:org_wide")),
):
    """
    Organization-wide analytics across all locations.
    
    Returns:
        - Aggregate metrics across all locations
        - Per-location metrics list
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    # Validate time period
    try:
        time_period = TimePeriod(period.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid period: {period}. Valid options: {[p.value for p in TimePeriod]}",
        )

    org_id = str(user.organization_id)
    async with get_user_scoped_client(user.access_token) as client:
        # Fetch locations for org
        locations = await client.select(
            "locations",
            filters={"organization_id": org_id, "is_active": True},
            order="name.asc",
        )

        start_dt, end_dt = get_time_period_range(time_period)
        prev_start_dt, prev_end_dt = get_previous_period_range(time_period)

        # Aggregate totals
        total_calls = 0
        total_appointments = 0
        total_duration_sum = 0.0
        total_duration_count = 0
        prev_total_calls = 0
        prev_total_appointments = 0
        prev_total_duration_sum = 0.0
        prev_total_duration_count = 0
        location_metrics: list[LocationMetrics] = []

        for location in locations:
            location_id = str(location["location_id"])
            location_filters = {"location_id": location_id}

            calls_count = await _get_calls_count(client, org_id, start_dt, end_dt, location_filters)
            appointments_count = await _get_appointments_count(
                client, org_id, start_dt, end_dt, location_filters
            )
            avg_duration = await _get_average_call_duration(
                client, org_id, start_dt, end_dt, location_filters
            )

            prev_calls = await _get_calls_count(
                client, org_id, prev_start_dt, prev_end_dt, location_filters
            )
            prev_appointments = await _get_appointments_count(
                client, org_id, prev_start_dt, prev_end_dt, location_filters
            )
            prev_avg_duration = await _get_average_call_duration(
                client, org_id, prev_start_dt, prev_end_dt, location_filters
            )

            total_calls += calls_count
            total_appointments += appointments_count
            if avg_duration > 0:
                total_duration_sum += avg_duration
                total_duration_count += 1

            prev_total_calls += prev_calls
            prev_total_appointments += prev_appointments
            if prev_avg_duration > 0:
                prev_total_duration_sum += prev_avg_duration
                prev_total_duration_count += 1

            location_metrics.append(
                LocationMetrics(
                    location_id=UUID(location_id),
                    location_name=location.get("name") or "Unknown",
                    metrics=DashboardMetrics(
                        number_of_calls=MetricValue(
                            value=calls_count,
                            percent_change=calculate_percent_change(calls_count, prev_calls),
                        ),
                        number_of_appointments=MetricValue(
                            value=appointments_count,
                            percent_change=calculate_percent_change(appointments_count, prev_appointments),
                        ),
                        average_call_duration=MetricValue(
                            value=round(avg_duration, 2),
                            percent_change=calculate_percent_change(avg_duration, prev_avg_duration),
                        ),
                    ),
                )
            )

        org_avg_duration = (
            total_duration_sum / total_duration_count if total_duration_count else 0.0
        )
        prev_org_avg_duration = (
            prev_total_duration_sum / prev_total_duration_count if prev_total_duration_count else 0.0
        )

        org_metrics = DashboardMetrics(
            number_of_calls=MetricValue(
                value=total_calls,
                percent_change=calculate_percent_change(total_calls, prev_total_calls),
            ),
            number_of_appointments=MetricValue(
                value=total_appointments,
                percent_change=calculate_percent_change(total_appointments, prev_total_appointments),
            ),
            average_call_duration=MetricValue(
                value=round(org_avg_duration, 2),
                percent_change=calculate_percent_change(org_avg_duration, prev_org_avg_duration),
            ),
        )

    return OrganizationAnalyticsResponse(
        metrics=org_metrics,
        locations=location_metrics,
        period=time_period.value,
    )


@router.get("/locations", response_model=list[LocationMetrics])
async def get_location_analytics(
    period: str = "today",
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("analytics:org_wide")),
):
    """Get per-location analytics list."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    try:
        time_period = TimePeriod(period.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid period: {period}. Valid options: {[p.value for p in TimePeriod]}",
        )

    org_id = str(user.organization_id)
    async with get_user_scoped_client(user.access_token) as client:
        locations = await client.select(
            "locations",
            filters={"organization_id": org_id, "is_active": True},
            order="name.asc",
        )

        metrics: list[LocationMetrics] = []
        start_dt, end_dt = get_time_period_range(time_period)
        prev_start_dt, prev_end_dt = get_previous_period_range(time_period)
        for location in locations:
            location_id = str(location["location_id"])
            location_filters = {"location_id": location_id}
            calls_count = await _get_calls_count(client, org_id, start_dt, end_dt, location_filters)
            appointments_count = await _get_appointments_count(client, org_id, start_dt, end_dt, location_filters)
            avg_duration = await _get_average_call_duration(client, org_id, start_dt, end_dt, location_filters)
            prev_calls = await _get_calls_count(
                client, org_id, prev_start_dt, prev_end_dt, location_filters
            )
            prev_appointments = await _get_appointments_count(
                client, org_id, prev_start_dt, prev_end_dt, location_filters
            )
            prev_avg_duration = await _get_average_call_duration(
                client, org_id, prev_start_dt, prev_end_dt, location_filters
            )

            metrics.append(
                LocationMetrics(
                    location_id=UUID(location_id),
                    location_name=location.get("name") or "Unknown",
                    metrics=DashboardMetrics(
                        number_of_calls=MetricValue(
                            value=calls_count,
                            percent_change=calculate_percent_change(calls_count, prev_calls),
                        ),
                        number_of_appointments=MetricValue(
                            value=appointments_count,
                            percent_change=calculate_percent_change(appointments_count, prev_appointments),
                        ),
                        average_call_duration=MetricValue(
                            value=round(avg_duration, 2),
                            percent_change=calculate_percent_change(avg_duration, prev_avg_duration),
                        ),
                    ),
                )
            )

    return metrics