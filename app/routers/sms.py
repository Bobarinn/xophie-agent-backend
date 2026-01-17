"""
SMS endpoints for sending appointment confirmations manually.

Supports both Bearer token auth (for frontend/receptionist) and
Agent API key auth (for AI agent).
"""
import logging
from datetime import datetime
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.api_key import verify_agent_api_key
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.sms import (
    send_appointment_confirmation_sms,
    is_sms_configured,
)
from app.utils.logging import audit_logger
from app.config import settings
import json

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/sms", tags=["sms"])


# =============================================================================
# SCHEMAS
# =============================================================================

class SendAppointmentConfirmationRequest(BaseModel):
    """Request to send appointment confirmation SMS."""
    appointment_id: UUID = Field(description="Appointment UUID to send confirmation for")
    custom_message: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Custom message to append (optional)",
    )
    include_confirmation_link: bool = Field(
        default=True,
        description="Include link to view/confirm appointment",
    )


class SMSResponse(BaseModel):
    """SMS send response."""
    success: bool
    message: str
    sms_sid: Optional[str] = None
    to_phone: Optional[str] = None


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.get("/status")
async def sms_status():
    """
    Check if SMS is configured and available.
    
    Returns whether Twilio credentials are set at the account level.
    Note: Individual organizations also need twilio_phone_number set.
    """
    configured = is_sms_configured()
    return {
        "sms_enabled": configured,
        "provider": "twilio" if configured else None,
        "note": "Organizations must have twilio_phone_number set to send SMS",
    }


@router.post("/appointment-confirmation", response_model=SMSResponse)
async def send_appointment_confirmation(
    data: SendAppointmentConfirmationRequest,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("appointment:read")),
):
    """
    Send appointment confirmation SMS to patient.
    
    **Authentication:** Bearer token (frontend/receptionist)
    
    **Requires:** 
    - appointment:read permission
    - Organization must have twilio_phone_number configured
    - Patient must have phone number on file
    
    Fetches appointment, patient, provider, and service type details
    to build a comprehensive confirmation message.
    """
    if not is_sms_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SMS service not configured (Twilio credentials missing)",
        )
    
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    org_id = str(user.organization_id)
    
    async with get_user_scoped_client(user.access_token) as client:
        # Fetch organization for Twilio phone
        orgs = await client.select(
            "organizations",
            filters={"organization_id": org_id},
            limit=1,
        )
        
        if not orgs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found",
            )
        
        org = orgs[0]
        org_twilio_phone = org.get("twilio_phone_number")
        
        if not org_twilio_phone:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization has no Twilio phone number configured",
            )
        
        # Fetch appointment
        appointments = await client.select(
            "appointments",
            filters={
                "appointment_id": str(data.appointment_id),
                "organization_id": org_id,
            },
            limit=1,
        )
        
        if not appointments:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )
        
        apt = appointments[0]
        
        # Fetch patient
        patients = await client.select(
            "patients",
            filters={"patient_id": str(apt["patient_id"])},
            limit=1,
        )
        
        if not patients:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found",
            )
        
        patient = patients[0]
        patient_phone = patient.get("phone")
        
        if not patient_phone:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Patient has no phone number on file",
            )
        
        # Fetch provider (optional)
        provider_name = None
        if apt.get("provider_id"):
            providers = await client.select(
                "providers",
                filters={"provider_id": str(apt["provider_id"])},
                limit=1,
            )
            if providers:
                provider_name = providers[0].get("name")
        
        # Fetch service type (optional)
        service_name = None
        if apt.get("service_type_id"):
            service_types = await client.select(
                "service_types",
                filters={"service_type_id": str(apt["service_type_id"])},
                limit=1,
            )
            if service_types:
                service_name = service_types[0].get("name")
    
    # Send SMS
    success, result_message, sms_sid = await send_appointment_confirmation_sms(
        patient_phone=patient_phone,
        patient_name=patient.get("full_name", "Patient"),
        appointment_id=str(data.appointment_id),
        appointment_date=str(apt.get("appointment_date")),
        appointment_time=str(apt.get("appointment_time")),
        from_phone=org_twilio_phone,
        provider_name=provider_name,
        service_name=service_name,
        practice_name=org.get("name"),
        custom_message=data.custom_message,
        include_link=data.include_confirmation_link,
    )
    
    # Audit log
    audit_logger.info(
        json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "sms_appointment_confirmation_manual",
            "success": success,
            "appointment_id": str(data.appointment_id),
            "patient_id": str(patient["patient_id"]),
            "organization_id": org_id,
            "user_id": str(user.user_id) if user.user_id else None,
            "sms_sid": sms_sid,
        })
    )
    
    return SMSResponse(
        success=success,
        message=result_message,
        sms_sid=sms_sid,
        to_phone=patient_phone if success else None,
    )


@router.post("/appointment-confirmation/agent", response_model=SMSResponse)
async def send_appointment_confirmation_agent(
    data: SendAppointmentConfirmationRequest,
    organization_id: str,
    _: None = Depends(verify_agent_api_key),
):
    """
    Send appointment confirmation SMS (agent endpoint).
    
    **Authentication:** X-API-Key header with AGENT_API_KEY
    
    **Query Parameters:**
    - organization_id: Required organization UUID
    
    **Requires:**
    - Organization must have twilio_phone_number configured
    - Patient must have phone number on file
    """
    if not is_sms_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SMS service not configured (Twilio credentials missing)",
        )
    
    async with get_admin_scoped_client() as client:
        # Fetch organization
        orgs = await client.select(
            "organizations",
            filters={"organization_id": organization_id},
            limit=1,
        )
        
        if not orgs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found",
            )
        
        org = orgs[0]
        org_twilio_phone = org.get("twilio_phone_number")
        
        if not org_twilio_phone:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization has no Twilio phone number configured",
            )
        
        # Fetch appointment
        appointments = await client.select(
            "appointments",
            filters={
                "appointment_id": str(data.appointment_id),
                "organization_id": organization_id,
            },
            limit=1,
        )
        
        if not appointments:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Appointment not found",
            )
        
        apt = appointments[0]
        
        # Fetch patient
        patients = await client.select(
            "patients",
            filters={"patient_id": str(apt["patient_id"])},
            limit=1,
        )
        
        if not patients:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found",
            )
        
        patient = patients[0]
        patient_phone = patient.get("phone")
        
        if not patient_phone:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Patient has no phone number on file",
            )
        
        # Fetch provider
        provider_name = None
        if apt.get("provider_id"):
            providers = await client.select(
                "providers",
                filters={"provider_id": str(apt["provider_id"])},
                limit=1,
            )
            if providers:
                provider_name = providers[0].get("name")
        
        # Fetch service type
        service_name = None
        if apt.get("service_type_id"):
            service_types = await client.select(
                "service_types",
                filters={"service_type_id": str(apt["service_type_id"])},
                limit=1,
            )
            if service_types:
                service_name = service_types[0].get("name")
    
    # Send SMS
    success, result_message, sms_sid = await send_appointment_confirmation_sms(
        patient_phone=patient_phone,
        patient_name=patient.get("full_name", "Patient"),
        appointment_id=str(data.appointment_id),
        appointment_date=str(apt.get("appointment_date")),
        appointment_time=str(apt.get("appointment_time")),
        from_phone=org_twilio_phone,
        provider_name=provider_name,
        service_name=service_name,
        practice_name=org.get("name"),
        custom_message=data.custom_message,
        include_link=data.include_confirmation_link,
    )
    
    # Audit log
    audit_logger.info(
        json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "sms_appointment_confirmation_agent",
            "success": success,
            "appointment_id": str(data.appointment_id),
            "patient_id": str(patient["patient_id"]),
            "organization_id": organization_id,
            "sms_sid": sms_sid,
        })
    )
    
    return SMSResponse(
        success=success,
        message=result_message,
        sms_sid=sms_sid,
        to_phone=patient_phone if success else None,
    )

