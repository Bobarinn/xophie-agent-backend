"""
Event-based notification utilities.

Handles sending SMS and email notifications for various events:
- Onboarding completion
- Appointment bookings
- Appointment cancellations
- Location creation
- And more...

This module provides a unified interface for event-driven notifications.
"""
import asyncio
import logging
from typing import Optional, Dict, Any
from datetime import datetime
import json

from app.config import settings
from app.utils.sms import send_sms as send_sms_message, is_sms_configured
from app.utils.email import send_email as send_email_message, is_email_configured
from app.utils.logging import audit_logger

logger = logging.getLogger(__name__)


# =============================================================================
# EVENT NOTIFICATION TYPES
# =============================================================================

class NotificationEvent:
    """Base class for notification events."""
    event_type: str
    organization_id: str
    location_id: Optional[str] = None


# =============================================================================
# ONBOARDING NOTIFICATIONS
# =============================================================================

async def send_onboarding_completion_notification(
    organization_id: str,
    organization_name: str,
    owner_email: str,
    owner_name: Optional[str] = None,
    location_name: Optional[str] = None,
    send_email: bool = True,
) -> Dict[str, Any]:
    """
    Send notification when organization onboarding is completed.
    
    Args:
        organization_id: Organization UUID
        organization_name: Organization name
        owner_email: Owner's email address
        owner_name: Owner's full name (optional)
        location_name: Default location name (optional)
        send_email: Whether to send email (default True)
    
    Returns:
        Dict with notification results
    """
    results = {
        "email": {"sent": False, "success": False, "message": None, "id": None},
    }
    
    if send_email and owner_email:
        if is_email_configured():
            try:
                # Build email content
                first_name = owner_name.split()[0] if owner_name else "there"
                subject = f"Welcome to {organization_name}!"
                
                html_body = f"""
                <html>
                <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                    <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                        <h2 style="color: #2563eb;">Welcome, {first_name}!</h2>
                        <p>Your organization <strong>{organization_name}</strong> has been successfully set up.</p>
                        
                        <h3 style="color: #2563eb;">What's Next?</h3>
                        <ul>
                            <li>✅ Your default location has been created{f' ({location_name})' if location_name else ''}</li>
                            <li>✅ Your AI assistant agent has been configured</li>
                            <li>📞 Purchase a phone number to start receiving calls</li>
                            <li>👥 Invite team members to your organization</li>
                            <li>⚙️ Customize your agent's behavior and settings</li>
                        </ul>
                        
                        <p style="margin-top: 30px;">
                            <a href="{settings.frontend_url}/dashboard" 
                               style="background-color: #2563eb; color: white; padding: 12px 24px; 
                                      text-decoration: none; border-radius: 5px; display: inline-block;">
                                Go to Dashboard
                            </a>
                        </p>
                        
                        <p style="margin-top: 30px; color: #666; font-size: 14px;">
                            If you have any questions, feel free to reach out to our support team.
                        </p>
                    </div>
                </body>
                </html>
                """
                
                text_body = f"""
Welcome, {first_name}!

Your organization {organization_name} has been successfully set up.

What's Next?
- Your default location has been created{f' ({location_name})' if location_name else ''}
- Your AI assistant agent has been configured
- Purchase a phone number to start receiving calls
- Invite team members to your organization
- Customize your agent's behavior and settings

Go to Dashboard: {settings.frontend_url}/dashboard

If you have any questions, feel free to reach out to our support team.
                """
                
                success, message, email_id = await send_email_message(
                    to_email=owner_email,
                    subject=subject,
                    html_body=html_body,
                    text_body=text_body,
                    from_name=settings.resend_from_name,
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
                        "event": "onboarding_completion_notification",
                        "success": success,
                        "organization_id": organization_id,
                        "owner_email": owner_email,
                        "email_id": email_id,
                        "error": None if success else message,
                    })
                )
                
                if success:
                    logger.info(f"✅ Onboarding email sent to {owner_email}")
                else:
                    logger.warning(f"⚠️ Onboarding email failed: {message}")
                    
            except Exception as e:
                logger.error(f"❌ Onboarding email error: {e}")
                results["email"]["message"] = str(e)
        else:
            results["email"]["message"] = "Email service not configured"
    else:
        if not owner_email:
            results["email"]["message"] = "Owner has no email address"
    
    return results


def trigger_onboarding_completion_notification_background(
    organization_id: str,
    organization_name: str,
    owner_email: str,
    owner_name: Optional[str] = None,
    location_name: Optional[str] = None,
) -> None:
    """
    Fire-and-forget background task to send onboarding completion notification.
    """
    try:
        asyncio.create_task(
            send_onboarding_completion_notification(
                organization_id=organization_id,
                organization_name=organization_name,
                owner_email=owner_email,
                owner_name=owner_name,
                location_name=location_name,
            )
        )
    except Exception as e:
        logger.error(f"Failed to trigger onboarding notification background task: {e}")


# =============================================================================
# APPOINTMENT NOTIFICATIONS
# =============================================================================

async def send_appointment_booking_notification(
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
    practice_name: Optional[str] = None,
    practice_phone: Optional[str] = None,
    org_twilio_phone: Optional[str] = None,
    send_sms: bool = True,
    send_email: bool = True,
) -> Dict[str, Any]:
    """
    Send notification when an appointment is booked.
    
    This is a wrapper around the existing appointment notification system
    for consistency with other event notifications.
    """
    from app.utils.notifications import send_appointment_notifications
    
    return await send_appointment_notifications(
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
        org_twilio_phone=org_twilio_phone,
        org_name=practice_name,
        org_phone=practice_phone,
        send_sms=send_sms,
        send_email=send_email,
    )


async def send_appointment_cancellation_notification(
    appointment_id: str,
    organization_id: str,
    patient_id: str,
    patient_name: str,
    patient_phone: Optional[str],
    patient_email: Optional[str],
    appointment_date: str,
    appointment_time: str,
    service_name: Optional[str] = None,
    practice_name: Optional[str] = None,
    practice_phone: Optional[str] = None,
    org_twilio_phone: Optional[str] = None,
    cancellation_reason: Optional[str] = None,
    send_sms: bool = True,
    send_email: bool = True,
) -> Dict[str, Any]:
    """
    Send notification when an appointment is cancelled.
    
    Args:
        appointment_id: Appointment UUID
        organization_id: Organization UUID
        patient_id: Patient UUID
        patient_name: Patient's full name
        patient_phone: Patient's phone number (for SMS)
        patient_email: Patient's email address (for email)
        appointment_date: Appointment date (YYYY-MM-DD)
        appointment_time: Appointment time (HH:MM:SS)
        service_name: Optional service type name
        practice_name: Optional practice/organization name
        practice_phone: Optional practice phone
        org_twilio_phone: Organization's Twilio phone number (for SMS)
        cancellation_reason: Optional reason for cancellation
        send_sms: Whether to send SMS (default True)
        send_email: Whether to send email (default True)
    
    Returns:
        Dict with notification results
    """
    results = {
        "sms": {"sent": False, "success": False, "message": None, "sid": None},
        "email": {"sent": False, "success": False, "message": None, "id": None},
    }
    
    # Format time nicely
    try:
        time_obj = datetime.strptime(str(appointment_time), "%H:%M:%S")
        time_formatted = time_obj.strftime("%I:%M %p").lstrip("0")
    except (ValueError, TypeError):
        try:
            time_obj = datetime.strptime(str(appointment_time), "%H:%M")
            time_formatted = time_obj.strftime("%I:%M %p").lstrip("0")
        except (ValueError, TypeError):
            time_formatted = str(appointment_time)
    
    first_name = patient_name.split()[0] if patient_name else "there"
    
    # Send SMS
    if send_sms and patient_phone and org_twilio_phone:
        if is_sms_configured():
            try:
                message = f"Hi {first_name}! Your appointment on {appointment_date} at {time_formatted}"
                if service_name:
                    message += f" for {service_name}"
                message += " has been cancelled."
                if cancellation_reason:
                    message += f"\nReason: {cancellation_reason}"
                if practice_phone:
                    message += f"\n\nCall us at {practice_phone} to reschedule."
                
                success, msg, sms_sid = await send_sms_message(
                    to_phone=patient_phone,
                    message=message,
                    from_phone=org_twilio_phone,
                )
                
                results["sms"] = {
                    "sent": True,
                    "success": success,
                    "message": msg,
                    "sid": sms_sid,
                }
                
                if success:
                    logger.info(f"✅ Cancellation SMS sent for appointment {appointment_id}")
                else:
                    logger.warning(f"⚠️ Cancellation SMS failed: {msg}")
                    
            except Exception as e:
                logger.error(f"❌ Cancellation SMS error: {e}")
                results["sms"]["message"] = str(e)
        else:
            results["sms"]["message"] = "SMS not configured"
    
    # Send Email
    if send_email and patient_email:
        if is_email_configured():
            try:
                subject = f"Appointment Cancelled - {appointment_date} at {time_formatted}"
                if practice_name:
                    subject = f"{practice_name}: {subject}"
                
                html_body = f"""
                <html>
                <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                    <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                        <h2 style="color: #dc2626;">Hi {first_name}!</h2>
                        <p>Your appointment has been cancelled.</p>
                        
                        <h3 style="color: #dc2626;">Cancelled Appointment Details</h3>
                        <ul>
                            <li><strong>Date:</strong> {appointment_date}</li>
                            <li><strong>Time:</strong> {time_formatted}</li>
                            {f'<li><strong>Service:</strong> {service_name}</li>' if service_name else ''}
                        </ul>
                        {f'<p><strong>Reason:</strong> {cancellation_reason}</p>' if cancellation_reason else ''}
                        
                        {f'<p>If you would like to reschedule, please call us at <strong>{practice_phone}</strong>.</p>' if practice_phone else ''}
                        
                        <p style="margin-top: 30px;">
                            <a href="{settings.frontend_url}/appointments" 
                               style="background-color: #2563eb; color: white; padding: 12px 24px; 
                                      text-decoration: none; border-radius: 5px; display: inline-block;">
                                Book New Appointment
                            </a>
                        </p>
                    </div>
                </body>
                </html>
                """
                
                text_body = f"""
Hi {first_name}!

Your appointment has been cancelled.

Cancelled Appointment Details:
Date: {appointment_date}
Time: {time_formatted}
{f'Service: {service_name}' if service_name else ''}

{f'Reason: {cancellation_reason}' if cancellation_reason else ''}

{f'If you would like to reschedule, please call us at {practice_phone}.' if practice_phone else ''}

Book New Appointment: {settings.frontend_url}/appointments
                """
                
                success, message, email_id = await send_email_message(
                    to_email=patient_email,
                    subject=subject,
                    html_body=html_body,
                    text_body=text_body,
                    from_name=practice_name or settings.resend_from_name,
                )
                
                results["email"] = {
                    "sent": True,
                    "success": success,
                    "message": message,
                    "id": email_id,
                }
                
                if success:
                    logger.info(f"✅ Cancellation email sent for appointment {appointment_id}")
                else:
                    logger.warning(f"⚠️ Cancellation email failed: {message}")
                    
            except Exception as e:
                logger.error(f"❌ Cancellation email error: {e}")
                results["email"]["message"] = str(e)
        else:
            results["email"]["message"] = "Email service not configured"
    
    # Audit log
    audit_logger.info(
        json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "appointment_cancellation_notification",
            "appointment_id": appointment_id,
            "organization_id": organization_id,
            "patient_id": patient_id,
            "sms_success": results["sms"].get("success"),
            "email_success": results["email"].get("success"),
        })
    )
    
    return results


# =============================================================================
# LOCATION CREATION NOTIFICATIONS
# =============================================================================

async def send_location_created_notification(
    organization_id: str,
    location_id: str,
    location_name: str,
    owner_email: Optional[str] = None,
    send_email: bool = True,
) -> Dict[str, Any]:
    """
    Send notification when a new location is created.
    
    Args:
        organization_id: Organization UUID
        location_id: Location UUID
        location_name: Location name
        owner_email: Owner's email address (optional)
        send_email: Whether to send email (default True)
    
    Returns:
        Dict with notification results
    """
    results = {
        "email": {"sent": False, "success": False, "message": None, "id": None},
    }
    
    if send_email and owner_email:
        if is_email_configured():
            try:
                subject = f"New Location Created: {location_name}"
                
                html_body = f"""
                <html>
                <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                    <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                        <h2 style="color: #2563eb;">New Location Created</h2>
                        <p>A new location <strong>{location_name}</strong> has been successfully created.</p>
                        
                        <ul>
                            <li>✅ Location configured</li>
                            <li>✅ AI assistant agent automatically created</li>
                            <li>📞 Purchase a phone number for this location to start receiving calls</li>
                        </ul>
                        
                        <p style="margin-top: 30px;">
                            <a href="{settings.frontend_url}/locations/{location_id}" 
                               style="background-color: #2563eb; color: white; padding: 12px 24px; 
                                      text-decoration: none; border-radius: 5px; display: inline-block;">
                                Manage Location
                            </a>
                        </p>
                    </div>
                </body>
                </html>
                """
                
                text_body = f"""
New Location Created

A new location {location_name} has been successfully created.

- Location configured
- AI assistant agent automatically created
- Purchase a phone number for this location to start receiving calls

Manage Location: {settings.frontend_url}/locations/{location_id}
                """
                
                success, message, email_id = await send_email_message(
                    to_email=owner_email,
                    subject=subject,
                    html_body=html_body,
                    text_body=text_body,
                    from_name=settings.resend_from_name,
                )
                
                results["email"] = {
                    "sent": True,
                    "success": success,
                    "message": message,
                    "id": email_id,
                }
                
                if success:
                    logger.info(f"✅ Location creation email sent to {owner_email}")
                else:
                    logger.warning(f"⚠️ Location creation email failed: {message}")
                    
            except Exception as e:
                logger.error(f"❌ Location creation email error: {e}")
                results["email"]["message"] = str(e)
        else:
            results["email"]["message"] = "Email service not configured"
    
    return results


def trigger_location_created_notification_background(
    organization_id: str,
    location_id: str,
    location_name: str,
    owner_email: Optional[str] = None,
) -> None:
    """
    Fire-and-forget background task to send location creation notification.
    """
    try:
        asyncio.create_task(
            send_location_created_notification(
                organization_id=organization_id,
                location_id=location_id,
                location_name=location_name,
                owner_email=owner_email,
            )
        )
    except Exception as e:
        logger.error(f"Failed to trigger location creation notification background task: {e}")


# =============================================================================
# USER INVITE NOTIFICATIONS
# =============================================================================

async def send_user_invite_notification(
    invite_email: str,
    invite_link: str,
    organization_name: str,
    role: str,
    location_name: Optional[str] = None,
    invited_by_name: Optional[str] = None,
    expires_in_days: int = 7,
    send_email: bool = True,
) -> Dict[str, Any]:
    """
    Send notification when a user is invited to join the organization.
    
    Args:
        invite_email: Invitee's email address
        invite_link: Invite acceptance link
        organization_name: Organization name
        role: Assigned role (receptionist, dentist, manager, admin)
        location_name: Optional location name (if role is location-specific)
        invited_by_name: Optional name of person who sent the invite
        expires_in_days: Number of days until invite expires
        send_email: Whether to send email (default True)
    
    Returns:
        Dict with notification results
    """
    results = {
        "email": {"sent": False, "success": False, "message": None, "id": None},
    }
    
    if send_email and invite_email:
        if is_email_configured():
            try:
                # Role display names
                role_display = {
                    "receptionist": "Receptionist",
                    "dentist": "Dentist",
                    "manager": "Manager",
                    "admin": "Administrator",
                    "owner": "Owner",
                }.get(role.lower(), role.title())
                
                subject = f"You've been invited to join {organization_name}"
                
                # Build location info if applicable
                location_info = ""
                if location_name:
                    location_info = f"<li><strong>Location:</strong> {location_name}</li>"
                
                invited_by_text = ""
                if invited_by_name:
                    invited_by_text = f"<p>You've been invited by <strong>{invited_by_name}</strong>.</p>"
                
                html_body = f"""
                <html>
                <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                    <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                        <h2 style="color: #2563eb;">You've Been Invited!</h2>
                        <p>You've been invited to join <strong>{organization_name}</strong> as a <strong>{role_display}</strong>.</p>
                        
                        {invited_by_text}
                        
                        <h3 style="color: #2563eb;">Your Role</h3>
                        <ul>
                            <li><strong>Role:</strong> {role_display}</li>
                            {location_info}
                        </ul>
                        
                        <p style="margin-top: 30px;">
                            <a href="{invite_link}" 
                               style="background-color: #2563eb; color: white; padding: 12px 24px; 
                                      text-decoration: none; border-radius: 5px; display: inline-block;">
                                Accept Invitation
                            </a>
                        </p>
                        
                        <p style="margin-top: 30px; color: #666; font-size: 14px;">
                            This invitation will expire in {expires_in_days} days.
                        </p>
                        
                        <p style="margin-top: 20px; color: #999; font-size: 12px;">
                            If you didn't expect this invitation, you can safely ignore this email.
                        </p>
                    </div>
                </body>
                </html>
                """
                
                text_body = f"""
You've Been Invited!

You've been invited to join {organization_name} as a {role_display}.

{invited_by_name and f"You've been invited by {invited_by_name}." or ""}

Your Role:
- Role: {role_display}
{location_name and f"- Location: {location_name}" or ""}

Accept your invitation: {invite_link}

This invitation will expire in {expires_in_days} days.

If you didn't expect this invitation, you can safely ignore this email.
                """
                
                success, message, email_id = await send_email_message(
                    to_email=invite_email,
                    subject=subject,
                    html_body=html_body,
                    text_body=text_body,
                    from_name=settings.resend_from_name,
                )
                
                results["email"] = {
                    "sent": True,
                    "success": success,
                    "message": message,
                    "id": email_id,
                }
                
                if success:
                    logger.info(f"✅ Invite email sent to {invite_email} for role {role}")
                else:
                    logger.warning(f"⚠️ Invite email failed: {message}")
                    
            except Exception as e:
                logger.error(f"❌ Invite email error: {e}")
                results["email"]["message"] = str(e)
        else:
            results["email"]["message"] = "Email service not configured"
    
    # Audit log
    audit_logger.info(
        json.dumps({
            "timestamp": datetime.utcnow().isoformat(),
            "event": "user_invite_notification",
            "invite_email": invite_email,
            "organization_name": organization_name,
            "role": role,
            "email_success": results["email"].get("success"),
        })
    )
    
    return results


def trigger_user_invite_notification_background(
    invite_email: str,
    invite_link: str,
    organization_name: str,
    role: str,
    location_name: Optional[str] = None,
    invited_by_name: Optional[str] = None,
    expires_in_days: int = 7,
) -> None:
    """
    Fire-and-forget background task to send user invite notification.
    """
    try:
        asyncio.create_task(
            send_user_invite_notification(
                invite_email=invite_email,
                invite_link=invite_link,
                organization_name=organization_name,
                role=role,
                location_name=location_name,
                invited_by_name=invited_by_name,
                expires_in_days=expires_in_days,
            )
        )
    except Exception as e:
        logger.error(f"Failed to trigger user invite notification background task: {e}")
