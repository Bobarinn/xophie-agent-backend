"""Patient routes with caching and real-time updates."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.schemas.patient import Patient, PatientCreate, PatientUpdate
from app.schemas.appointment import Appointment
from app.supabase.client import get_user_scoped_client
from app.utils.logging import log_audit
from app.utils.pagination import PaginationParams, PaginatedResponse
from app.utils.websocket_manager import manager as ws_manager
from app.utils.cache import (
    _cache,
    entity_cache_key,
    invalidate_patients_cache,
    CACHE_TTL,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/patients", tags=["patients"])


@router.get("", response_model=PaginatedResponse[Patient])
async def list_patients(
    search: str | None = None,
    pagination: PaginationParams = Depends(),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("patient:read")),
):
    """List patients for the current organization with optional search."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        filters = {"organization_id": user.organization_id}

        # Simple search by name (PostgREST ilike filter)
        if search:
            # Note: PostgREST doesn't support ilike directly in filters
            # We'll fetch and filter in Python for simplicity
            # In production, use PostgREST RPC function or full-text search
            patients = await client.select(
                "patients",
                filters=filters,
                order="created_at.desc",
            )
            # Filter by search term
            patients = [
                p
                for p in patients
                if search.lower() in p.get("full_name", "").lower()
                or search.lower() in p.get("email", "").lower()
                or search.lower() in p.get("phone", "").lower()
            ]
            total = len(patients)
            # Apply pagination
            patients = patients[pagination.offset : pagination.offset + pagination.limit]
        else:
            patients = await client.select(
                "patients",
                filters=filters,
                order="created_at.desc",
                limit=pagination.limit,
                offset=pagination.offset,
            )
            # Get total count
            all_patients = await client.select(
                "patients",
                filters=filters,
            )
            total = len(all_patients)

    return PaginatedResponse.create(
        [Patient(**p) for p in patients], total, pagination.page, pagination.page_size
    )


@router.get("/{patient_id}", response_model=Patient)
async def get_patient(
    patient_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("patient:read")),
):
    """Get a specific patient."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        patients = await client.select(
            "patients",
            filters={"patient_id": str(patient_id), "organization_id": user.organization_id},
        )

    if not patients:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )

    return Patient(**patients[0])


@router.get("/{patient_id}/appointments", response_model=list[Appointment])
async def get_patient_appointments(
    patient_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:read")),
):
    """Get all appointments for a specific patient."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        # Verify patient belongs to organization
        patients = await client.select(
            "patients",
            filters={"patient_id": str(patient_id), "organization_id": user.organization_id},
        )

        if not patients:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
            )

        # Get appointments for this patient
        appointments = await client.select(
            "appointments",
            filters={
                "patient_id": str(patient_id),
                "organization_id": user.organization_id,
            },
            order="appointment_date.desc,appointment_time.desc",
        )

    return [Appointment(**apt) for apt in appointments]


@router.post("", response_model=Patient, status_code=status.HTTP_201_CREATED)
async def create_patient(
    data: PatientCreate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("patient:write")),
):
    """Create a new patient."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        patients = await client.insert(
            "patients",
            {
                "organization_id": user.organization_id,
                **data.model_dump(),
            },
        )

    if not patients:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create patient",
        )

    patient_id = patients[0]["patient_id"]
    log_audit(user, "/patients", "create", "patient", str(patient_id))

    # Invalidate cache
    await invalidate_patients_cache(str(user.organization_id))

    # Broadcast WebSocket event for real-time updates
    patient_data = patients[0]
    await ws_manager.broadcast_event(
        organization_id=str(user.organization_id),
        event_type="patient_created",
        data={
            "patient_id": str(patient_data["patient_id"]),
            "full_name": patient_data.get("full_name"),
            "email": patient_data.get("email"),
            "phone": patient_data.get("phone"),
            "date_of_birth": patient_data.get("date_of_birth"),
        },
        entity_type="patient",
        entity_id=str(patient_id),
    )

    return Patient(**patients[0])


@router.patch("/{patient_id}", response_model=Patient)
async def update_patient(
    patient_id: UUID,
    data: PatientUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("patient:write")),
):
    """Update a patient."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    update_data = data.model_dump(exclude_unset=True)

    async with get_user_scoped_client(user.access_token) as client:
        patients = await client.update(
            "patients",
            {"patient_id": str(patient_id), "organization_id": user.organization_id},
            update_data,
        )

    if not patients:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found"
        )

    log_audit(
        user,
        f"/patients/{patient_id}",
        "update",
        "patient",
        str(patient_id),
        {"updated_fields": list(update_data.keys())},
    )

    # Invalidate cache
    await invalidate_patients_cache(str(user.organization_id), str(patient_id))

    # Broadcast WebSocket event for real-time updates
    patient_data = patients[0]
    await ws_manager.broadcast_event(
        organization_id=str(user.organization_id),
        event_type="patient_updated",
        data={
            "patient_id": str(patient_data["patient_id"]),
            "full_name": patient_data.get("full_name"),
            "email": patient_data.get("email"),
            "phone": patient_data.get("phone"),
            "date_of_birth": patient_data.get("date_of_birth"),
            "changes": list(update_data.keys()),
        },
        entity_type="patient",
        entity_id=str(patient_id),
    )

    return Patient(**patients[0])

