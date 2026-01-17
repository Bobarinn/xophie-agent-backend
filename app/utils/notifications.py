"""
Notification orchestration utilities.

Handles sending SMS and email notifications after appointment creation.
Runs asynchronously to not block the main request.
"""
import asyncio
import logging
from typing import Optional, Dict, Any
from datetime import datetime
import json

from app.config import settings
from app.utils.sms import send_appointment_confirmation_sms, is_sms_configured
from app.utils.email import send_appointment_confirmation_email, is_email_configured
from app.utils.logging import audit_logger

logger = logging.getLogger(__name__)


async def send_appointment_notifications(
    appointment_id: str,
    organization_id: str,
    patient_id: str,
    patient_name: str,
    patient_phone: Optional[str],
    patient_email: Optional[str],
    appointment_date: str,
    appointment_time: str,
    provider_name: Optional[str] = None,
    service_name: Optional[str] = None,
    preparation_instructions: Optional[str] = None,
    org_twilio_phone: Optional[str] = None,
    org_name: Optional[str] = None,
    org_email: Optional[str] = None,
    org_address: Optional[str] = None,
    org_phone: Optional[str] = None,
    send_sms: bool = True,
    send_email: bool = True,
) -> Dict[str, Any]:
    """
    Send appointment confirmation notifications (SMS and/or email).
    
    This function can be called directly or via fire-and-forget background task.
    
    Args:
        appointment_id: Appointment UUID
        organization_id: Organization UUID (for audit)
        patient_id: Patient UUID (for audit)
        patient_name: Patient's full name
        patient_phone: Patient's phone number (for SMS)
        patient_email: Patient's email address (for email)
        appointment_date: Appointment date (YYYY-MM-DD)
        appointment_time: Appointment time (HH:MM:SS)
        provider_name: Optional provider name
        service_name: Optional service type name
        preparation_instructions: Optional preparation instructions
        org_twilio_phone: Organization's Twilio phone number (for SMS from)
        org_name: Organization/practice name
        org_email: Organization email (for email from)
        org_address: Organization address (for email)
        org_phone: Organization phone (for email)
        send_sms: Whether to send SMS (default True)
        send_email: Whether to send email (default True)
    
    Returns:
        Dict with results: {"sms": {...}, "email": {...}}
    """
    results = {
        "sms": {"sent": False, "success": False, "message": None, "sid": None},
        "email": {"sent": False, "success": False, "message": None, "id": None},
    }
    
    # Send SMS
    if send_sms and settings.auto_send_appointment_sms:
        if patient_phone and org_twilio_phone:
            if is_sms_configured():
                try:
                    success, message, sms_sid = await send_appointment_confirmation_sms(
                        patient_phone=patient_phone,
                        patient_name=patient_name,
                        appointment_id=appointment_id,
                        appointment_date=appointment_date,
                        appointment_time=appointment_time,
                        from_phone=org_twilio_phone,
                        provider_name=provider_name,
                        service_name=service_name,
                        practice_name=org_name,
                    )
                    
                    results["sms"] = {
                        "sent": True,
                        "success": success,
                        "message": message,
                        "sid": sms_sid,
                    }
                    
                    # Audit log
                    audit_logger.info(
                        json.dumps({
                            "timestamp": datetime.utcnow().isoformat(),
                            "event": "appointment_sms_notification",
                            "success": success,
                            "appointment_id": appointment_id,
                            "patient_id": patient_id,
                            "organization_id": organization_id,
                            "sms_sid": sms_sid,
                            "error": None if success else message,
                        })
                    )
                    
                    if success:
                        logger.info(f"✅ SMS sent for appointment {appointment_id}")
                    else:
                        logger.warning(f"⚠️ SMS failed for appointment {appointment_id}: {message}")
                        
                except Exception as e:
                    logger.error(f"❌ SMS error for appointment {appointment_id}: {e}")
                    results["sms"]["message"] = str(e)
            else:
                results["sms"]["message"] = "Twilio credentials not configured"
        else:
            if not patient_phone:
                results["sms"]["message"] = "Patient has no phone number"
            elif not org_twilio_phone:
                results["sms"]["message"] = "Organization has no Twilio phone number"
    
    # Send Email
    if send_email and settings.auto_send_appointment_email:
        if patient_email:
            if is_email_configured():
                try:
                    success, message, email_id = await send_appointment_confirmation_email(
                        patient_email=patient_email,
                        patient_name=patient_name,
                        appointment_id=appointment_id,
                        appointment_date=appointment_date,
                        appointment_time=appointment_time,
                        from_email=org_email,
                        from_name=org_name,
                        provider_name=provider_name,
                        service_name=service_name,
                        practice_name=org_name,
                        practice_address=org_address,
                        practice_phone=org_phone,
                        preparation_instructions=preparation_instructions,
                    )
                    
                    results["email"] = {
                        "sent": True,
                        "success": success,
                        "message": message,
                        "id": email_id,
                    }
                    
                    # Audit log
                    audit_logger.info(
                        json.dumps({
                            "timestamp": datetime.utcnow().isoformat(),
                            "event": "appointment_email_notification",
                            "success": success,
                            "appointment_id": appointment_id,
                            "patient_id": patient_id,
                            "organization_id": organization_id,
                            "email_id": email_id,
                            "error": None if success else message,
                        })
                    )
                    
                    if success:
                        logger.info(f"✅ Email sent for appointment {appointment_id}")
                    else:
                        logger.warning(f"⚠️ Email failed for appointment {appointment_id}: {message}")
                        
                except Exception as e:
                    logger.error(f"❌ Email error for appointment {appointment_id}: {e}")
                    results["email"]["message"] = str(e)
            else:
                results["email"]["message"] = "Email service not configured"
        else:
            results["email"]["message"] = "Patient has no email address"
    
    return results


def trigger_appointment_notifications_background(
    appointment_id: str,
    organization_id: str,
    patient_id: str,
    patient_name: str,
    patient_phone: Optional[str],
    patient_email: Optional[str],
    appointment_date: str,
    appointment_time: str,
    provider_name: Optional[str] = None,
    service_name: Optional[str] = None,
    preparation_instructions: Optional[str] = None,
    org_twilio_phone: Optional[str] = None,
    org_name: Optional[str] = None,
    org_email: Optional[str] = None,
    org_address: Optional[str] = None,
    org_phone: Optional[str] = None,
) -> None:
    """
    Fire-and-forget background task to send notifications.
    
    This won't block the main request. Errors are logged but not raised.
    """
    try:
        asyncio.create_task(
            send_appointment_notifications(
                appointment_id=appointment_id,
                organization_id=organization_id,
                patient_id=patient_id,
                patient_name=patient_name,
                patient_phone=patient_phone,
                patient_email=patient_email,
                appointment_date=appointment_date,
                appointment_time=appointment_time,
                provider_name=provider_name,
                service_name=service_name,
                preparation_instructions=preparation_instructions,
                org_twilio_phone=org_twilio_phone,
                org_name=org_name,
                org_email=org_email,
                org_address=org_address,
                org_phone=org_phone,
            )
        )
    except Exception as e:
        logger.error(f"Failed to trigger notification background task: {e}")

