"""Patient routes with caching and real-time updates."""
import logging
from typing import Optional, List
from datetime import date
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, status, Query, Header
from uuid import UUID
from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.location_access import build_location_filters, ensure_location_access
from app.auth.api_key import verify_agent_api_key
from app.schemas.patient import Patient, PatientCreate, PatientUpdate
from app.schemas.appointment import Appointment
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit, audit_logger
from app.utils.pagination import PaginationParams, PaginatedResponse
from app.utils.websocket_manager import manager as ws_manager
from app.utils.cache import (
    _cache,
    entity_cache_key,
    invalidate_patients_cache,
    CACHE_TTL,
)
from app.utils.idempotency import (
    check_idempotency_key,
    store_idempotency_key,
    generate_patient_idempotency_key,
)
import json
from datetime import datetime

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/patients", tags=["patients"])


# =============================================================================
# AGENT SCHEMAS
# =============================================================================

class PatientCreateFromAgent(BaseModel):
    """Schema for agent-initiated patient creation/update."""
    organization_id: str = Field(description="Organization UUID")
    location_id: str = Field(description="Location UUID")
    full_name: str = Field(min_length=1, max_length=255, description="Patient full name")
    date_of_birth: Optional[date] = Field(default=None, description="Date of birth (YYYY-MM-DD)")
    phone: Optional[str] = Field(default=None, max_length=30, description="Phone number (E.164 format preferred)")
    email: Optional[str] = Field(default=None, max_length=255, description="Email address")
    address: Optional[str] = Field(default=None, max_length=500, description="Patient address")
    insurance_provider: Optional[str] = Field(default=None, max_length=255, description="Insurance provider")
    insurance_id: Optional[str] = Field(default=None, max_length=100, description="Insurance ID")
    notes: Optional[str] = Field(default=None, max_length=2000, description="Medical notes")


class PatientAgentResponse(BaseModel):
    """Response for agent patient creation/update."""
    patient_id: UUID
    is_new: bool
    updated_fields: List[str] = Field(default_factory=list)
    patient: Patient


# =============================================================================
# AGENT ENDPOINT
# =============================================================================

@router.post(
    "/agent",
    response_model=PatientAgentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_agent_api_key)],
    tags=["agent"],
)
async def create_or_update_patient_from_agent(
    data: PatientCreateFromAgent,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    x_call_id: Optional[str] = Header(None, alias="X-Call-ID"),
):
    """
    Create or update a patient from the AI agent.
    
    **Authentication:** Requires X-API-Key header with valid agent API key.
    
    **Headers:**
    - `X-API-Key`: Required. Agent API key.
    - `Idempotency-Key`: Optional. Prevents duplicate patient creation.
    - `X-Call-ID`: Optional. For tracing/logging purposes.
    
    **Lookup Priority (backend enforced):**
    1. Phone match - if phone provided and matches existing patient
    2. Email match - if email provided and matches existing patient  
    3. Name + DOB match - if full_name + date_of_birth match existing patient
    
    **Behavior:**
    - If match found: Updates the existing patient with any new fields
    - If no match: Creates a new patient record
    
    **Response:**
    - `patient_id`: UUID of the patient (new or existing)
    - `is_new`: true if created, false if updated
    - `updated_fields`: list of fields that were updated (empty for new patients)
    - `patient`: full patient object
    """
    org_id = data.organization_id
    location_id = data.location_id
    
    # Check idempotency key first (if provided)
    if idempotency_key:
        exists, cached_response = await check_idempotency_key(idempotency_key, namespace="patients")
        if exists and cached_response:
            logger.info(f"Idempotency hit for patient creation: {idempotency_key}")
            return cached_response
    
    async with get_admin_scoped_client() as client:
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

        existing_patient = None
        match_type = None
        
        # Priority 1: Phone match
        if data.phone:
            normalized_phone = _normalize_phone(data.phone)
            patients = await client.select(
                "patients",
                filters={"organization_id": org_id, "location_id": location_id, "phone": normalized_phone},
                limit=1,
            )
            if patients:
                existing_patient = patients[0]
                match_type = "phone"
        
        # Priority 2: Email match
        if not existing_patient and data.email:
            patients = await client.select(
                "patients",
                filters={
                    "organization_id": org_id,
                    "location_id": location_id,
                    "email": data.email.lower(),
                },
                limit=1,
            )
            if patients:
                existing_patient = patients[0]
                match_type = "email"
        
        # Priority 3: Name + DOB match
        if not existing_patient and data.full_name and data.date_of_birth:
            patients = await client.select(
                "patients",
                filters={
                    "organization_id": org_id,
                    "location_id": location_id,
                    "full_name": data.full_name,
                    "date_of_birth": data.date_of_birth.isoformat(),
                },
                limit=1,
            )
            if patients:
                existing_patient = patients[0]
                match_type = "name_dob"
        
        if existing_patient:
            # UPDATE existing patient
            patient_id = existing_patient["patient_id"]
            update_data = {}
            updated_fields = []
            
            # Build update data with changed fields only
            if data.phone:
                normalized = _normalize_phone(data.phone)
                if existing_patient.get("phone") != normalized:
                    update_data["phone"] = normalized
                    updated_fields.append("phone")
            
            if data.email and existing_patient.get("email") != data.email.lower():
                update_data["email"] = data.email.lower()
                updated_fields.append("email")
            
            if data.full_name and existing_patient.get("full_name") != data.full_name:
                update_data["full_name"] = data.full_name
                updated_fields.append("full_name")
            
            if data.date_of_birth:
                existing_dob = existing_patient.get("date_of_birth")
                if existing_dob != data.date_of_birth.isoformat():
                    update_data["date_of_birth"] = data.date_of_birth.isoformat()
                    updated_fields.append("date_of_birth")
            
            if data.address and existing_patient.get("address") != data.address:
                update_data["address"] = data.address
                updated_fields.append("address")
            
            if data.insurance_provider and existing_patient.get("insurance_provider") != data.insurance_provider:
                update_data["insurance_provider"] = data.insurance_provider
                updated_fields.append("insurance_provider")
            
            if data.insurance_id and existing_patient.get("insurance_id") != data.insurance_id:
                update_data["insurance_id"] = data.insurance_id
                updated_fields.append("insurance_id")
            
            if data.notes and existing_patient.get("notes") != data.notes:
                update_data["notes"] = data.notes
                updated_fields.append("notes")
            
            if update_data:
                # Perform update
                updated = await client.update(
                    "patients",
                    {"patient_id": str(patient_id)},
                    update_data,
                )
                if updated:
                    existing_patient = updated[0]
            
            audit_logger.info(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "patient_updated_by_agent",
                    "patient_id": str(patient_id),
                    "organization_id": org_id,
                    "location_id": location_id,
                    "match_type": match_type,
                    "updated_fields": updated_fields,
                    "x_call_id": x_call_id,
                })
            )
            
            # Invalidate cache
            await invalidate_patients_cache(org_id, str(patient_id))
            
            response = PatientAgentResponse(
                patient_id=patient_id,
                is_new=False,
                updated_fields=updated_fields,
                patient=Patient(**existing_patient),
            )
        else:
            # CREATE new patient
            insert_data = {
                "organization_id": org_id,
                "location_id": location_id,
                "full_name": data.full_name,
            }
            
            if data.phone:
                insert_data["phone"] = _normalize_phone(data.phone)
            if data.email:
                insert_data["email"] = data.email.lower()
            if data.date_of_birth:
                insert_data["date_of_birth"] = data.date_of_birth.isoformat()
            if data.address:
                insert_data["address"] = data.address
            if data.insurance_provider:
                insert_data["insurance_provider"] = data.insurance_provider
            if data.insurance_id:
                insert_data["insurance_id"] = data.insurance_id
            if data.notes:
                insert_data["notes"] = data.notes
            
            patients = await client.insert("patients", insert_data)
            
            if not patients:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to create patient",
                )
            
            patient_data = patients[0]
            patient_id = patient_data["patient_id"]
            
            audit_logger.info(
                json.dumps({
                    "timestamp": datetime.utcnow().isoformat(),
                    "event": "patient_created_by_agent",
                    "patient_id": str(patient_id),
                    "organization_id": org_id,
                    "location_id": location_id,
                    "x_call_id": x_call_id,
                })
            )
            
            # Invalidate cache
            await invalidate_patients_cache(org_id)
            
            # Broadcast WebSocket event
            await ws_manager.broadcast_event(
                organization_id=org_id,
                event_type="patient_created",
                data={
                    "patient_id": str(patient_id),
                    "full_name": patient_data.get("full_name"),
                    "source": "agent",
                },
                entity_type="patient",
                entity_id=str(patient_id),
            )
            
            response = PatientAgentResponse(
                patient_id=patient_id,
                is_new=True,
                updated_fields=[],
                patient=Patient(**patient_data),
            )
    
    # Store in idempotency cache if key was provided
    if idempotency_key:
        await store_idempotency_key(
            idempotency_key,
            response.model_dump(mode="json"),
            namespace="patients",
        )
    
    return response


def _normalize_phone(phone: str) -> str:
    """
    Normalize phone number for consistent matching.
    Removes all non-digit characters except leading +.
    """
    if not phone:
        return phone
    
    if phone.startswith('+'):
        return '+' + ''.join(c for c in phone[1:] if c.isdigit())
    else:
        cleaned = ''.join(c for c in phone if c.isdigit())
        # Assume US if 10 digits
        if len(cleaned) == 10:
            return '+1' + cleaned
        elif len(cleaned) == 11 and cleaned.startswith('1'):
            return '+' + cleaned
        else:
            return '+' + cleaned


# =============================================================================
# PATIENT LOOKUP SCHEMA & ENDPOINT (Agent)
# =============================================================================

class PatientLookupRequest(BaseModel):
    """Request for patient lookup (read-only, does not create)."""
    organization_id: str = Field(description="Organization UUID")
    location_id: str = Field(description="Location UUID")
    phone: Optional[str] = Field(default=None, description="Phone number to search")
    email: Optional[str] = Field(default=None, description="Email to search")
    name: Optional[str] = Field(default=None, description="Patient name to search")
    dob: Optional[date] = Field(default=None, description="Date of birth (YYYY-MM-DD)")


class PatientLookupPatient(BaseModel):
    """Patient info returned by lookup."""
    patient_id: UUID
    full_name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    date_of_birth: Optional[date] = None
    address: Optional[str] = None
    insurance_provider: Optional[str] = None
    insurance_id: Optional[str] = None


class PatientLookupResponse(BaseModel):
    """Response for patient lookup."""
    found: bool
    multiple: bool = False
    count: int = 0
    message: Optional[str] = None
    patient: Optional[PatientLookupPatient] = None


@router.post(
    "/agent/lookup",
    response_model=PatientLookupResponse,
    dependencies=[Depends(verify_agent_api_key)],
    tags=["agent"],
)
async def lookup_patient_from_agent(data: PatientLookupRequest):
    """
    Look up a patient by phone, email, or name+DOB. Does NOT create.
    
    **Authentication:** Requires X-API-Key header with valid agent API key.
    
    **Lookup Priority:**
    1. Phone match (normalized)
    2. Email match (case-insensitive)
    3. Name + DOB exact match
    4. Name partial match (if multiple, returns count)
    
    **Response Cases:**
    - `found: true, patient: {...}` — Single match found
    - `found: true, multiple: true, count: N` — Multiple matches, need more criteria
    - `found: false, patient: null` — No match found
    """
    org_id = data.organization_id
    location_id = data.location_id
    
    async with get_admin_scoped_client() as client:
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

        # Priority 1: Phone match
        if data.phone:
            normalized_phone = _normalize_phone(data.phone)
            patients = await client.select(
                "patients",
                filters={"organization_id": org_id, "location_id": location_id, "phone": normalized_phone},
                limit=5,
            )
            if len(patients) == 1:
                p = patients[0]
                return PatientLookupResponse(
                    found=True,
                    count=1,
                    patient=PatientLookupPatient(
                        patient_id=p["patient_id"],
                        full_name=p.get("full_name", ""),
                        phone=p.get("phone"),
                        email=p.get("email"),
                        date_of_birth=p.get("date_of_birth"),
                        address=p.get("address"),
                        insurance_provider=p.get("insurance_provider"),
                        insurance_id=p.get("insurance_id"),
                    ),
                )
            elif len(patients) > 1:
                return PatientLookupResponse(
                    found=True,
                    multiple=True,
                    count=len(patients),
                    message="Multiple patients match this phone number. Need more specific criteria.",
                )
        
        # Priority 2: Email match
        if data.email:
            patients = await client.select(
                "patients",
                filters={
                    "organization_id": org_id,
                    "location_id": location_id,
                    "email": data.email.lower(),
                },
                limit=5,
            )
            if len(patients) == 1:
                p = patients[0]
                return PatientLookupResponse(
                    found=True,
                    count=1,
                    patient=PatientLookupPatient(
                        patient_id=p["patient_id"],
                        full_name=p.get("full_name", ""),
                        phone=p.get("phone"),
                        email=p.get("email"),
                        date_of_birth=p.get("date_of_birth"),
                        address=p.get("address"),
                        insurance_provider=p.get("insurance_provider"),
                        insurance_id=p.get("insurance_id"),
                    ),
                )
            elif len(patients) > 1:
                return PatientLookupResponse(
                    found=True,
                    multiple=True,
                    count=len(patients),
                    message="Multiple patients match this email. Need more specific criteria.",
                )
        
        # Priority 3: Name + DOB exact match
        if data.name and data.dob:
            patients = await client.select(
                "patients",
                filters={
                    "organization_id": org_id,
                    "location_id": location_id,
                    "full_name": data.name,
                    "date_of_birth": data.dob.isoformat(),
                },
                limit=5,
            )
            if len(patients) == 1:
                p = patients[0]
                return PatientLookupResponse(
                    found=True,
                    count=1,
                    patient=PatientLookupPatient(
                        patient_id=p["patient_id"],
                        full_name=p.get("full_name", ""),
                        phone=p.get("phone"),
                        email=p.get("email"),
                        date_of_birth=p.get("date_of_birth"),
                        address=p.get("address"),
                        insurance_provider=p.get("insurance_provider"),
                        insurance_id=p.get("insurance_id"),
                    ),
                )
            elif len(patients) > 1:
                return PatientLookupResponse(
                    found=True,
                    multiple=True,
                    count=len(patients),
                    message="Multiple patients match this name and date of birth.",
                )
        
        # Priority 4: Name partial match (case-insensitive)
        if data.name:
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
                p = matches[0]
                return PatientLookupResponse(
                    found=True,
                    count=1,
                    patient=PatientLookupPatient(
                        patient_id=p["patient_id"],
                        full_name=p.get("full_name", ""),
                        phone=p.get("phone"),
                        email=p.get("email"),
                        date_of_birth=p.get("date_of_birth"),
                        address=p.get("address"),
                        insurance_provider=p.get("insurance_provider"),
                        insurance_id=p.get("insurance_id"),
                    ),
                )
            elif len(matches) > 1:
                return PatientLookupResponse(
                    found=True,
                    multiple=True,
                    count=len(matches),
                    message=f"Found {len(matches)} patients matching '{data.name}'. Need date of birth or phone to narrow down.",
                )
    
    # No match found
    return PatientLookupResponse(
        found=False,
        count=0,
        message="No patient found matching the provided criteria.",
    )


# =============================================================================
# USER ENDPOINTS
# =============================================================================


@router.get("", response_model=PaginatedResponse[Patient])
async def list_patients(
    search: str | None = None,
    date_of_birth: str | None = None,
    location_id: str | None = None,
    pagination: PaginationParams = Depends(),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("patient:read")),
):
    """
    List patients for the current organization with optional search and filters.
    
    **Search & Filter Options:**
    - `search`: Search across full_name, email, phone (case-insensitive substring match)
    - `date_of_birth`: Filter by exact date of birth (YYYY-MM-DD format)
    
    **Caching:** Results are cached for 2 minutes. Cache is invalidated on create/update.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id = str(user.organization_id)
    
    # Build cache key based on filters
    cache_suffix = f"list:p{pagination.page}:s{pagination.page_size}"
    if search:
        cache_suffix += f":q{search.lower()}"
    if date_of_birth:
        cache_suffix += f":dob{date_of_birth}"
    cache_key = entity_cache_key(
        "patients",
        org_id,
        suffix=cache_suffix,
        location_id=location_id,
    )
    
    # Try cache first (only for non-search queries to avoid cache explosion)
    if not search:
        cached_data = await _cache.get(cache_key)
        if cached_data is not None:
            logger.debug(f"Cache hit: patients list for org {org_id}")
            return cached_data

    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(user, client, location_id)
        filters = {"organization_id": user.organization_id, **location_filters}
        
        # Add date_of_birth filter if provided
        if date_of_birth:
            filters["date_of_birth"] = date_of_birth

        # Fetch patients
        if search:
            # Search requires fetching all and filtering in Python
            patients = await client.select(
                "patients",
                filters=filters,
                order="created_at.desc",
            )
            # Filter by search term (case-insensitive across name, email, phone)
            # Use `or ""` to handle None values (not just missing keys)
            search_lower = search.lower()
            patients = [
                p
                for p in patients
                if search_lower in (p.get("full_name") or "").lower()
                or search_lower in (p.get("email") or "").lower()
                or search_lower in (p.get("phone") or "").lower()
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

    result = PaginatedResponse.create(
        [Patient(**p) for p in patients], total, pagination.page, pagination.page_size
    )
    
    # Cache the result (only for non-search queries)
    if not search:
        await _cache.set(cache_key, result, CACHE_TTL["patients"])
    
    return result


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

    async with get_user_scoped_client(user.access_token) as client:
        patient_location_id = str(patients[0].get("location_id"))
        if patient_location_id:
            await ensure_location_access(user, client, patient_location_id)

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

        patient_location_id = str(patients[0].get("location_id"))
        if patient_location_id:
            await ensure_location_access(user, client, patient_location_id)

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
        await ensure_location_access(user, client, str(data.location_id))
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
            "location_id": str(patient_data.get("location_id")),
        },
        entity_type="patient",
        entity_id=str(patient_id),
        location_id=str(patient_data.get("location_id")),
        broadcast_scope="location",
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
        if "location_id" in update_data and update_data["location_id"]:
            await ensure_location_access(user, client, str(update_data["location_id"]))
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
            "location_id": str(patient_data.get("location_id")),
        },
        entity_type="patient",
        entity_id=str(patient_id),
        location_id=str(patient_data.get("location_id")),
        broadcast_scope="location",
    )

    return Patient(**patients[0])

