"""
SMS utilities using Twilio.

Supports sending appointment confirmation links to patients.
Uses organization-specific Twilio phone numbers from the organizations table.
"""
import logging
from typing import Optional, Tuple
from datetime import datetime

from app.config import settings

logger = logging.getLogger(__name__)

# Lazy-initialized Twilio client
_twilio_client = None


def get_twilio_client():
    """Get or create Twilio client."""
    global _twilio_client
    
    if _twilio_client is not None:
        return _twilio_client
    
    if not settings.twilio_account_sid or not settings.twilio_auth_token:
        logger.warning("Twilio credentials not configured")
        return None
    
    try:
        from twilio.rest import Client
        _twilio_client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        return _twilio_client
    except ImportError:
        logger.error("Twilio package not installed. Run: pip install twilio")
        return None
    except Exception as e:
        logger.error(f"Failed to initialize Twilio client: {e}")
        return None


def is_sms_configured() -> bool:
    """Check if SMS is properly configured at the account level."""
    return bool(settings.twilio_account_sid and settings.twilio_auth_token)


async def send_sms(
    to_phone: str,
    message: str,
    from_phone: str,
) -> Tuple[bool, str, Optional[str]]:
    """
    Send an SMS message via Twilio.
    
    Args:
        to_phone: Recipient phone number (E.164 format preferred)
        message: SMS message body (max ~1600 chars for multi-segment)
        from_phone: Sender phone number (organization's Twilio number)
    
    Returns:
        Tuple of (success, message, sms_sid)
    """
    if not is_sms_configured():
        return (False, "SMS not configured. Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN.", None)
    
    if not from_phone:
        return (False, "Organization has no Twilio phone number configured.", None)
    
    client = get_twilio_client()
    if not client:
        return (False, "Failed to initialize Twilio client", None)
    
    try:
        from twilio.base.exceptions import TwilioRestException
        
        # Normalize phone numbers
        normalized_to = normalize_phone_for_sms(to_phone)
        normalized_from = normalize_phone_for_sms(from_phone)
        
        sms = client.messages.create(
            body=message,
            from_=normalized_from,
            to=normalized_to,
        )
        
        logger.info(f"SMS sent successfully: SID={sms.sid}, to={normalized_to}, from={normalized_from}")
        return (True, "SMS sent successfully", sms.sid)
        
    except Exception as e:
        error_msg = str(e)
        # Check if it's a Twilio-specific error
        if hasattr(e, 'msg'):
            error_msg = e.msg
        logger.error(f"SMS send error: {error_msg}")
        return (False, f"Failed to send SMS: {error_msg}", None)


def normalize_phone_for_sms(phone: str) -> str:
    """
    Normalize phone number to E.164 format for Twilio.
    
    Examples:
        "555-123-4567" -> "+15551234567" (assumes US)
        "+1 (555) 123-4567" -> "+15551234567"
        "+15551234567" -> "+15551234567"
    """
    if not phone:
        return ""
    
    # Remove all non-digit characters except leading +
    if phone.startswith('+'):
        cleaned = '+' + ''.join(c for c in phone[1:] if c.isdigit())
    else:
        cleaned = ''.join(c for c in phone if c.isdigit())
    
    # If no country code, assume US (+1)
    if not cleaned.startswith('+'):
        if len(cleaned) == 10:
            cleaned = '+1' + cleaned
        elif len(cleaned) == 11 and cleaned.startswith('1'):
            cleaned = '+' + cleaned
        else:
            # Just add + and hope for the best
            cleaned = '+' + cleaned
    
    return cleaned


def build_appointment_confirmation_message(
    patient_name: str,
    appointment_date: str,
    appointment_time: str,
    provider_name: Optional[str] = None,
    service_name: Optional[str] = None,
    practice_name: Optional[str] = None,
    confirmation_link: Optional[str] = None,
) -> str:
    """
    Build appointment confirmation SMS message.
    
    Returns a concise message suitable for SMS (aim for <160 chars for single segment).
    """
    # Format time nicely
    try:
        time_obj = datetime.strptime(str(appointment_time), "%H:%M:%S")
        time_formatted = time_obj.strftime("%I:%M %p").lstrip("0")
    except:
        try:
            time_obj = datetime.strptime(str(appointment_time), "%H:%M")
            time_formatted = time_obj.strftime("%I:%M %p").lstrip("0")
        except:
            time_formatted = str(appointment_time)
    
    # Get first name
    first_name = patient_name.split()[0] if patient_name else "there"
    
    # Build message
    lines = []
    
    if practice_name:
        lines.append(f"Hi {first_name}! Your appointment at {practice_name} is confirmed:")
    else:
        lines.append(f"Hi {first_name}! Your appointment is confirmed:")
    
    lines.append(f"📅 {appointment_date} at {time_formatted}")
    
    if service_name:
        lines.append(f"🦷 {service_name}")
    
    if provider_name:
        lines.append(f"👨‍⚕️ {provider_name}")
    
    if confirmation_link:
        lines.append(f"\nView details: {confirmation_link}")
    
    return "\n".join(lines)


async def send_appointment_confirmation_sms(
    patient_phone: str,
    patient_name: str,
    appointment_id: str,
    appointment_date: str,
    appointment_time: str,
    from_phone: str,
    provider_name: Optional[str] = None,
    service_name: Optional[str] = None,
    practice_name: Optional[str] = None,
    custom_message: Optional[str] = None,
    include_link: bool = True,
) -> Tuple[bool, str, Optional[str]]:
    """
    Send appointment confirmation SMS to patient.
    
    This is a convenience function that builds the message and sends it.
    
    Args:
        patient_phone: Patient's phone number
        patient_name: Patient's full name
        appointment_id: Appointment UUID for confirmation link
        appointment_date: Appointment date (YYYY-MM-DD)
        appointment_time: Appointment time (HH:MM:SS)
        from_phone: Organization's Twilio phone number
        provider_name: Optional provider name
        service_name: Optional service type name
        practice_name: Optional practice/organization name
        custom_message: Optional custom message to append
        include_link: Whether to include confirmation link
    
    Returns:
        Tuple of (success, message, sms_sid)
    """
    if not patient_phone:
        return (False, "Patient has no phone number on file", None)
    
    if not from_phone:
        return (False, "Organization has no Twilio phone number configured", None)
    
    # Build confirmation link
    confirmation_link = None
    if include_link:
        confirmation_link = f"{settings.frontend_url}/appointments/{appointment_id}"
    
    # Build message
    message = build_appointment_confirmation_message(
        patient_name=patient_name,
        appointment_date=str(appointment_date),
        appointment_time=str(appointment_time),
        provider_name=provider_name,
        service_name=service_name,
        practice_name=practice_name,
        confirmation_link=confirmation_link,
    )
    
    # Append custom message if provided
    if custom_message:
        message += f"\n\n{custom_message}"
    
    # Send SMS
    return await send_sms(
        to_phone=patient_phone,
        message=message,
        from_phone=from_phone,
    )

