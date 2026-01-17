"""
Email utilities - PLACEHOLDER.

This module provides a placeholder for email functionality.
Email provider integration (SendGrid, AWS SES, etc.) should be implemented here.

TODO: Implement with your preferred email provider:
- SendGrid: https://sendgrid.com/
- AWS SES: https://aws.amazon.com/ses/
- Mailgun: https://www.mailgun.com/
- Postmark: https://postmarkapp.com/
"""
import logging
from typing import Optional, Tuple, List
from datetime import datetime

from app.config import settings

logger = logging.getLogger(__name__)


def is_email_configured() -> bool:
    """
    Check if email service is configured.
    
    TODO: Update this when you implement your email provider.
    """
    # Placeholder - always returns False until email is configured
    return False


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
    Send an email.
    
    Args:
        to_email: Recipient email address
        subject: Email subject line
        html_body: HTML content of the email
        text_body: Plain text content (optional, for email clients that don't support HTML)
        from_email: Sender email address (from organization settings)
        from_name: Sender display name (e.g., practice name)
        reply_to: Reply-to email address
    
    Returns:
        Tuple of (success, message, email_id)
    
    TODO: Implement with your email provider (SendGrid, AWS SES, etc.)
    """
    if not is_email_configured():
        logger.info(f"[EMAIL PLACEHOLDER] Would send email to {to_email}: {subject}")
        return (False, "Email service not configured. This is a placeholder.", None)
    
    # TODO: Implement actual email sending here
    # Example for SendGrid:
    # 
    # import sendgrid
    # from sendgrid.helpers.mail import Mail, Email, To, Content
    # 
    # sg = sendgrid.SendGridAPIClient(api_key=settings.sendgrid_api_key)
    # message = Mail(
    #     from_email=Email(from_email, from_name),
    #     to_emails=To(to_email),
    #     subject=subject,
    #     html_content=html_body,
    # )
    # response = sg.send(message)
    # return (True, "Email sent", response.headers.get('X-Message-Id'))
    
    return (False, "Email not implemented", None)


def build_appointment_confirmation_email(
    patient_name: str,
    appointment_date: str,
    appointment_time: str,
    provider_name: Optional[str] = None,
    service_name: Optional[str] = None,
    practice_name: Optional[str] = None,
    practice_address: Optional[str] = None,
    practice_phone: Optional[str] = None,
    confirmation_link: Optional[str] = None,
    preparation_instructions: Optional[str] = None,
) -> Tuple[str, str, str]:
    """
    Build appointment confirmation email content.
    
    Returns:
        Tuple of (subject, html_body, text_body)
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
    
    first_name = patient_name.split()[0] if patient_name else "there"
    
    # Subject
    subject = f"Appointment Confirmed - {appointment_date} at {time_formatted}"
    if practice_name:
        subject = f"{practice_name}: {subject}"
    
    # HTML Body
    html_parts = [
        f"<h2>Hi {first_name}!</h2>",
        "<p>Your appointment has been confirmed.</p>",
        "<h3>Appointment Details</h3>",
        "<ul>",
        f"<li><strong>Date:</strong> {appointment_date}</li>",
        f"<li><strong>Time:</strong> {time_formatted}</li>",
    ]
    
    if service_name:
        html_parts.append(f"<li><strong>Service:</strong> {service_name}</li>")
    
    if provider_name:
        html_parts.append(f"<li><strong>Provider:</strong> {provider_name}</li>")
    
    html_parts.append("</ul>")
    
    if practice_name:
        html_parts.append(f"<h3>{practice_name}</h3>")
        if practice_address:
            html_parts.append(f"<p>{practice_address}</p>")
        if practice_phone:
            html_parts.append(f"<p>Phone: {practice_phone}</p>")
    
    if preparation_instructions:
        html_parts.append("<h3>Preparation Instructions</h3>")
        html_parts.append(f"<p>{preparation_instructions}</p>")
    
    if confirmation_link:
        html_parts.append(f'<p><a href="{confirmation_link}">View or manage your appointment</a></p>')
    
    html_parts.append("<p>We look forward to seeing you!</p>")
    
    html_body = "\n".join(html_parts)
    
    # Plain text body
    text_parts = [
        f"Hi {first_name}!",
        "",
        "Your appointment has been confirmed.",
        "",
        "APPOINTMENT DETAILS",
        f"Date: {appointment_date}",
        f"Time: {time_formatted}",
    ]
    
    if service_name:
        text_parts.append(f"Service: {service_name}")
    
    if provider_name:
        text_parts.append(f"Provider: {provider_name}")
    
    text_parts.append("")
    
    if practice_name:
        text_parts.append(practice_name)
        if practice_address:
            text_parts.append(practice_address)
        if practice_phone:
            text_parts.append(f"Phone: {practice_phone}")
        text_parts.append("")
    
    if preparation_instructions:
        text_parts.append("PREPARATION INSTRUCTIONS")
        text_parts.append(preparation_instructions)
        text_parts.append("")
    
    if confirmation_link:
        text_parts.append(f"View your appointment: {confirmation_link}")
        text_parts.append("")
    
    text_parts.append("We look forward to seeing you!")
    
    text_body = "\n".join(text_parts)
    
    return (subject, html_body, text_body)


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
    
    # Build email content
    subject, html_body, text_body = build_appointment_confirmation_email(
        patient_name=patient_name,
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

