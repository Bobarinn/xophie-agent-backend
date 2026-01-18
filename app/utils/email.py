"""
Email utilities using Resend.

This module provides email functionality using Resend as the email provider.
Resend: https://resend.com/
"""
import logging
from typing import Optional, Tuple

from app.config import settings

logger = logging.getLogger(__name__)

# Resend module (lazy import)
_resend_initialized = False


def _ensure_resend_initialized():
    """Ensure Resend API key is set."""
    global _resend_initialized
    
    if _resend_initialized:
        return True
    
    if not settings.resend_api_key:
        logger.warning("Resend API key not configured")
        return False
    
    try:
        import resend
        resend.api_key = settings.resend_api_key
        _resend_initialized = True
        return True
    except ImportError:
        logger.error("Resend package not installed. Run: pip install resend")
        return False
    except Exception as e:
        logger.error(f"Failed to initialize Resend: {e}")
        return False


def is_email_configured() -> bool:
    """
    Check if email service is properly configured.
    
    Requires:
    - RESEND_API_KEY environment variable
    - RESEND_FROM_EMAIL environment variable (optional, can use org email)
    """
    return bool(settings.resend_api_key)


async def send_email(
    to_email: str,
    subject: str,
    html_body: str,
    text_body: Optional[str] = None,
    from_email: Optional[str] = None,
    from_name: Optional[str] = None,
    reply_to: Optional[str] = None,
) -> Tuple[bool, str, Optional[str]]:
    """
    Send an email using Resend.
    
    Args:
        to_email: Recipient email address
        subject: Email subject line
        html_body: HTML content of the email
        text_body: Plain text content (optional, for email clients that don't support HTML)
        from_email: Sender email address (from organization settings or RESEND_FROM_EMAIL)
        from_name: Sender display name (e.g., practice name)
        reply_to: Reply-to email address
    
    Returns:
        Tuple of (success, message, email_id)
    """
    if not is_email_configured():
        logger.warning(f"Email not configured. Would send to {to_email}: {subject}")
        return (False, "Email service not configured. Set RESEND_API_KEY.", None)
    
    if not _ensure_resend_initialized():
        return (False, "Failed to initialize Resend", None)
    
    # Use default from_email if not provided
    if not from_email:
        from_email = settings.resend_from_email
        if not from_email:
            return (False, "No from_email provided and RESEND_FROM_EMAIL not configured", None)
    
    # Use default from_name if not provided
    if not from_name:
        from_name = settings.resend_from_name
    
    try:
        import resend
        
        params = {
            "from": f"{from_name} <{from_email}>" if from_name else from_email,
            "to": [to_email],
            "subject": subject,
            "html": html_body,
        }
        
        # Add text body if provided
        if text_body:
            params["text"] = text_body
        
        # Add reply_to if provided
        if reply_to:
            params["reply_to"] = [reply_to]
        
        response = resend.Emails.send(params)
        
        # Resend returns an object with 'id' field
        email_id = response.get("id") if response else None
        
        logger.info(f"✅ Email sent successfully: ID={email_id}, to={to_email}, from={from_email}")
        return (True, "Email sent successfully", email_id)
        
    except Exception as e:
        error_msg = str(e)
        logger.error(f"❌ Email send error: {error_msg}")
        return (False, f"Failed to send email: {error_msg}", None)


# Time formatting moved to email_templates.py


async def send_appointment_notification_to_provider(
    provider_email: str,
    provider_name: str,
    appointment_id: str,
    appointment_date: str,
    appointment_time: str,
    patient_name: str,
    patient_phone: Optional[str] = None,
    patient_email: Optional[str] = None,
    service_name: Optional[str] = None,
    location_name: Optional[str] = None,
    appointment_link: Optional[str] = None,
    notes: Optional[str] = None,
    from_email: Optional[str] = None,
    from_name: Optional[str] = None,
) -> Tuple[bool, str, Optional[str]]:
    """
    Send appointment notification email to provider/dentist/organization.
    
    Uses Xophie branding for provider-facing emails.
    
    Returns:
        Tuple of (success, message, email_id)
    """
    if not provider_email:
        return (False, "Provider has no email on file", None)
    
    # Build appointment link
    if not appointment_link:
        appointment_link = f"{settings.frontend_url}/appointments/{appointment_id}"
    
    # Build email content using new design-guide template
    from app.utils.email_templates import build_appointment_notification_email_provider
    
    subject, html_body, text_body = build_appointment_notification_email_provider(
        provider_name=provider_name,
        appointment_id=appointment_id,
        appointment_date=str(appointment_date),
        appointment_time=str(appointment_time),
        patient_name=patient_name,
        patient_phone=patient_phone,
        patient_email=patient_email,
        service_name=service_name,
        location_name=location_name,
        appointment_link=appointment_link,
        notes=notes,
    )
    
    # Send email - use Xophie branding for provider emails
    from_name = from_name or "Xophie"
    
    return await send_email(
        to_email=provider_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        from_email=from_email,
        from_name=from_name,
    )


# Old build function removed - templates now in email_templates.py


async def send_appointment_confirmation_email(
    patient_email: str,
    patient_name: str,
    appointment_id: str,
    appointment_date: str,
    appointment_time: str,
    from_email: Optional[str] = None,
    from_name: Optional[str] = None,
    provider_name: Optional[str] = None,
    service_name: Optional[str] = None,
    practice_name: Optional[str] = None,
    practice_address: Optional[str] = None,
    practice_phone: Optional[str] = None,
    preparation_instructions: Optional[str] = None,
    include_link: bool = True,
) -> Tuple[bool, str, Optional[str]]:
    """
    Send appointment confirmation email to patient.
    
    This is a convenience function that builds the email and sends it.
    
    Returns:
        Tuple of (success, message, email_id)
    """
    if not patient_email:
        return (False, "Patient has no email on file", None)
    
    # Build confirmation link
    confirmation_link = None
    if include_link:
        confirmation_link = f"{settings.frontend_url}/appointments/{appointment_id}"
    
    # Build email content using new design-guide template
    from app.utils.email_templates import build_appointment_confirmation_email_patient
    
    subject, html_body, text_body = build_appointment_confirmation_email_patient(
        patient_name=patient_name,
        appointment_id=appointment_id,
        appointment_date=str(appointment_date),
        appointment_time=str(appointment_time),
        provider_name=provider_name,
        service_name=service_name,
        practice_name=practice_name,
        practice_address=practice_address,
        practice_phone=practice_phone,
        confirmation_link=confirmation_link,
        preparation_instructions=preparation_instructions,
    )
    
    # Send email
    return await send_email(
        to_email=patient_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        from_email=from_email,
        from_name=from_name or practice_name,
    )

