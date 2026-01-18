"""
Email template builders following the design guide.

These templates use table-based layouts for maximum email client compatibility
and follow the brand design system.

Company: Xophie, Inc.
Domain: xophie.ai
"""
from typing import Optional, Tuple
from datetime import datetime

from app.config import settings

# Company branding
COMPANY_NAME = "Xophie"
COMPANY_FULL_NAME = "Xophie, Inc."
COMPANY_DOMAIN = "xophie.ai"
COMPANY_URL = f"https://{COMPANY_DOMAIN}"


def _format_time_for_email(time_str: str) -> str:
    """Format time string for email display."""
    try:
        time_obj = datetime.strptime(str(time_str), "%H:%M:%S")
        return time_obj.strftime("%I:%M %p").lstrip("0")
    except (ValueError, TypeError):
        try:
            time_obj = datetime.strptime(str(time_str), "%H:%M")
            return time_obj.strftime("%I:%M %p").lstrip("0")
        except (ValueError, TypeError):
            return str(time_str)


def _build_email_base_template(
    content_html: str,
    practice_name: Optional[str] = None,
    practice_address: Optional[str] = None,
    practice_phone: Optional[str] = None,
    is_provider_email: bool = False,
) -> str:
    """Build base email template with header and footer following design guide.
    
    Args:
        content_html: Main email content HTML
        practice_name: Practice/organization name (for patient emails)
        practice_address: Practice address
        practice_phone: Practice phone number
        is_provider_email: If True, uses Xophie branding; if False, uses practice branding
    """
    frontend_url = settings.frontend_url
    
    # Format address and phone for footer
    footer_address = ""
    if practice_address:
        footer_address = f'<p style="font-family: -apple-system, BlinkMacSystemFont, \'Segoe UI\', \'Helvetica Neue\', Arial, sans-serif; font-size: 13px; line-height: 1.5; color: #64748b; margin: 0 0 16px 0;">{practice_address}'
        if practice_phone:
            footer_address += f'<br>Phone: {practice_phone}'
        footer_address += '</p>'
    
    # Use practice name for patient emails, Xophie for provider emails
    if is_provider_email:
        footer_org_name = COMPANY_NAME
        footer_links = f'''
                  <a href="{frontend_url}" target="_blank" style="color: #3b82f6; text-decoration: none; margin: 0 8px;">Dashboard</a> •
                  <a href="{COMPANY_URL}" target="_blank" style="color: #3b82f6; text-decoration: none; margin: 0 8px;">Website</a>'''
        footer_copyright = f"© 2026 {COMPANY_FULL_NAME}. All rights reserved."
    else:
        footer_org_name = practice_name or "Dental Office"
        footer_links = f'''
                  <a href="{frontend_url}/appointments" target="_blank" style="color: #3b82f6; text-decoration: none; margin: 0 8px;">Manage Appointments</a>'''
        footer_copyright = f"© 2026 {footer_org_name}. All rights reserved. Powered by {COMPANY_NAME}."
    
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="X-UA-Compatible" content="IE=edge">
  <title>Appointment Notification</title>
  <style>
    @media only screen and (max-width: 620px) {{
      .email-container {{
        width: 100% !important;
        max-width: 100% !important;
      }}
      .mobile-padding {{
        padding-left: 16px !important;
        padding-right: 16px !important;
      }}
    }}
  </style>
</head>
<body style="margin: 0; padding: 0; background-color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;">
  <!-- Outer Container -->
  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background-color: #f8fafc;">
    <tr>
      <td align="center" style="padding: 40px 20px;">
        <!-- Main Email Container (600px) -->
        <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="600" class="email-container" style="max-width: 600px; background-color: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 6px rgba(0, 0, 0, 0.05);">
          
          {content_html}
          
          <!-- Footer -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 32px 40px; text-align: center;">
                <!-- Organization Info -->
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; line-height: 1.5; color: #334155; margin: 0 0 8px 0;">
                  <strong>{footer_org_name}</strong>
                </p>
                {footer_address}
                <!-- Divider -->
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
                  <tr>
                    <td style="border-top: 1px solid #e2e8f0;"></td>
                  </tr>
                </table>
                <!-- Footer Links -->
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 12px; line-height: 1.4; color: #94a3b8; margin: 0 0 16px 0;">
                  {footer_links}
                </p>
                <!-- Legal Text -->
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 11px; line-height: 1.4; color: #94a3b8; margin: 0;">
                  {footer_copyright}
                </p>
              </td>
            </tr>
          </table>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def build_appointment_confirmation_email_patient(
    patient_name: str,
    appointment_id: str,
    appointment_date: str,
    appointment_time: str,
    provider_name: Optional[str] = None,
    service_name: Optional[str] = None,
    practice_name: Optional[str] = None,
    practice_address: Optional[str] = None,
    practice_phone: Optional[str] = None,
    location_name: Optional[str] = None,
    confirmation_link: Optional[str] = None,
    preparation_instructions: Optional[str] = None,
) -> Tuple[str, str, str]:
    """
    Build appointment confirmation email for patient following design guide.
    
    Uses practice branding (not Xophie) for patient-facing emails.
    
    Returns:
        Tuple of (subject, html_body, text_body)
    """
    time_formatted = _format_time_for_email(appointment_time)
    first_name = patient_name.split()[0] if patient_name else "there"
    
    # Subject
    if provider_name:
        subject = f"Your appointment with {provider_name} is confirmed ✓"
    else:
        subject = f"Appointment Confirmed - {appointment_date} at {time_formatted}"
    if practice_name:
        subject = f"{practice_name}: {subject}"
    
    # Build confirmation link
    if not confirmation_link:
        confirmation_link = f"{settings.frontend_url}/appointments/{appointment_id}"
    
    # Header with Icon
    header_html = """
          <!-- Header with Icon -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td style="background: linear-gradient(135deg, #eff6ff 0%, #f0fdfa 100%); padding: 40px; text-align: center; border-bottom: 1px solid #e2e8f0;">
                <!-- Icon Container -->
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 0 auto 16px;">
                  <tr>
                    <td style="width: 64px; height: 64px; background: linear-gradient(135deg, rgba(59, 130, 246, 0.1) 0%, rgba(20, 184, 166, 0.1) 100%); border-radius: 16px; text-align: center; vertical-align: middle;">
                      <span style="font-size: 32px;">📅</span>
                    </td>
                  </tr>
                </table>
                <!-- Title -->
                <h1 style="font-family: Georgia, 'Times New Roman', Times, serif; font-size: 32px; font-weight: 300; line-height: 1.2; color: #1a1a2e; margin: 0;">
                  Appointment Confirmed
                </h1>
              </td>
            </tr>
          </table>
    """
    
    # Content Body
    content_body = f"""
          <!-- Content Body -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td class="mobile-padding" style="padding: 32px 40px 24px; text-align: center;">
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; line-height: 1.6; color: #334155; margin: 0 0 24px 0;">
                  Hi {first_name}! We're looking forward to seeing you on <strong>{appointment_date}</strong> at <strong>{time_formatted}</strong>.
                </p>
              </td>
            </tr>
          </table>
    """
    
    # Success Status Card
    status_card_html = """
          <!-- Success Status Card -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
            <tr>
              <td class="mobile-padding" style="padding: 0 40px;">
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                  <tr>
                    <td style="background-color: #f0fdf4; border-left: 4px solid #22c55e; border-radius: 8px; padding: 20px;">
                      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                        <tr>
                          <td style="width: 24px; vertical-align: top; padding-right: 12px;">
                            <div style="width: 24px; height: 24px; background-color: #22c55e; border-radius: 50%; text-align: center; line-height: 24px;">
                              <span style="color: #ffffff; font-size: 16px; font-weight: bold;">✓</span>
                            </div>
                          </td>
                          <td style="vertical-align: top;">
                            <h3 style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #16a34a; margin: 0 0 4px 0;">
                              Booking Confirmed
                            </h3>
                            <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; line-height: 1.5; color: #15803d; margin: 0;">
                              Your appointment has been successfully scheduled.
                            </p>
                          </td>
                        </tr>
                      </table>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
          </table>
    """
    
    # Appointment Details Table - build rows dynamically
    details_rows = []
    
    # Patient Name row
    details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Patient Name
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {patient_name}
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    # Date & Time row
    details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Date & Time
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {appointment_date}<br>
                  <span style="font-size: 14px; font-weight: 500; color: #64748b;">{time_formatted}</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    # Provider row
    if provider_name:
        details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Provider
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {provider_name}
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    # Service row
    if service_name:
        details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Service
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {service_name}
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    # Location row (last, no border-bottom)
    location_display = location_name or practice_address or ""
    if location_display:
        details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Location
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {location_display}
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    details_table_html = f"""
          <!-- Appointment Details Table -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
            <tr>
              <td class="mobile-padding" style="padding: 0 40px;">
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden;">
                  <!-- Table Header -->
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                    <tr>
                      <td style="background: linear-gradient(90deg, #eff6ff 0%, #f0fdfa 100%); padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
                        <h3 style="font-family: Georgia, 'Times New Roman', Times, serif; font-size: 20px; font-weight: 300; color: #1a1a2e; margin: 0;">
                          Appointment Summary
                        </h3>
                      </td>
                    </tr>
                  </table>
                  <!-- Table Rows -->
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                    {''.join(details_rows)}
                  </table>
                </table>
              </td>
            </tr>
          </table>
    """
    
    # Preparation Instructions (if provided)
    prep_instructions_html = ""
    if preparation_instructions:
        prep_instructions_html = f"""
          <!-- Preparation Instructions -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
            <tr>
              <td class="mobile-padding" style="padding: 0 40px;">
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background-color: #fefce8; border-left: 4px solid #eab308; border-radius: 8px; padding: 20px;">
                  <tr>
                    <td>
                      <h3 style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #ca8a04; margin: 0 0 8px 0;">
                        Preparation Instructions
                      </h3>
                      <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; line-height: 1.5; color: #a16207; margin: 0;">
                        {preparation_instructions}
                      </p>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
          </table>
    """
    
    # Primary CTA Button
    cta_html = f"""
          <!-- Primary CTA Button -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 24px auto;">
            <tr>
              <td style="background: linear-gradient(135deg, #3b82f6 0%, #14b8a6 100%); border-radius: 8px; box-shadow: 0 4px 6px rgba(59, 130, 246, 0.2);">
                <a href="{confirmation_link}" target="_blank" style="display: inline-block; padding: 14px 32px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #ffffff; text-decoration: none; text-align: center;">
                  View Appointment Details
                </a>
              </td>
            </tr>
          </table>
    """
    
    # Assemble HTML
    content_html = header_html + content_body + status_card_html + details_table_html + prep_instructions_html + cta_html
    
    html_body = _build_email_base_template(
        content_html,
        practice_name=practice_name,
        practice_address=practice_address,
        practice_phone=practice_phone,
        is_provider_email=False,  # Patient email uses practice branding
    )
    
    # Plain text body
    text_parts = [
        f"Hi {first_name}!",
        "",
        "Your appointment has been confirmed.",
        "",
        "APPOINTMENT SUMMARY",
        f"Patient: {patient_name}",
        f"Date: {appointment_date}",
        f"Time: {time_formatted}",
    ]
    
    if provider_name:
        text_parts.append(f"Provider: {provider_name}")
    if service_name:
        text_parts.append(f"Service: {service_name}")
    if location_display:
        text_parts.append(f"Location: {location_display}")
    
    text_parts.append("")
    text_parts.append(f"View your appointment: {confirmation_link}")
    text_parts.append("")
    
    if preparation_instructions:
        text_parts.append("PREPARATION INSTRUCTIONS")
        text_parts.append(preparation_instructions)
        text_parts.append("")
    
    text_parts.append("We look forward to seeing you!")
    
    text_body = "\n".join(text_parts)
    
    return (subject, html_body, text_body)


def build_appointment_notification_email_provider(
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
) -> Tuple[str, str, str]:
    """
    Build appointment notification email for provider/dentist/organization.
    
    Uses Xophie branding for provider-facing emails.
    
    Returns:
        Tuple of (subject, html_body, text_body)
    """
    time_formatted = _format_time_for_email(appointment_time)
    
    # Subject
    subject = f"New Appointment: {patient_name} on {appointment_date} at {time_formatted}"
    
    # Build appointment link
    if not appointment_link:
        appointment_link = f"{settings.frontend_url}/appointments/{appointment_id}"
    
    # Header with Icon (using Xophie branding)
    header_html = f"""
          <!-- Header with Icon -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td style="background: linear-gradient(135deg, #6366f1 0%, #3b82f6 100%); padding: 40px; text-align: center; border-bottom: 1px solid #e2e8f0;">
                <!-- Icon Container -->
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 0 auto 16px;">
                  <tr>
                    <td style="width: 64px; height: 64px; background: rgba(255, 255, 255, 0.2); border-radius: 16px; text-align: center; vertical-align: middle;">
                      <span style="font-size: 32px; color: #ffffff;">📋</span>
                    </td>
                  </tr>
                </table>
                <!-- Title -->
                <h1 style="font-family: Georgia, 'Times New Roman', Times, serif; font-size: 32px; font-weight: 300; line-height: 1.2; color: #ffffff; margin: 0;">
                  New Appointment Scheduled
                </h1>
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: rgba(255, 255, 255, 0.9); margin: 8px 0 0 0;">
                  {COMPANY_NAME} Appointment Notification
                </p>
              </td>
            </tr>
          </table>
    """
    
    # Content Body
    content_body = f"""
          <!-- Content Body -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td class="mobile-padding" style="padding: 32px 40px 24px;">
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; line-height: 1.6; color: #334155; margin: 0 0 16px 0;">
                  Hi {provider_name.split()[0] if provider_name else 'there'},
                </p>
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; line-height: 1.6; color: #334155; margin: 0 0 24px 0;">
                  A new appointment has been scheduled in your calendar.
                </p>
              </td>
            </tr>
          </table>
    """
    
    # Info Status Card
    status_card_html = """
          <!-- Info Status Card -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
            <tr>
              <td class="mobile-padding" style="padding: 0 40px;">
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                  <tr>
                    <td style="background-color: #eff6ff; border-left: 4px solid #3b82f6; border-radius: 8px; padding: 20px;">
                      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                        <tr>
                          <td style="width: 24px; vertical-align: top; padding-right: 12px;">
                            <div style="width: 24px; height: 24px; background-color: #3b82f6; border-radius: 50%; text-align: center; line-height: 24px;">
                              <span style="color: #ffffff; font-size: 16px; font-weight: bold;">ℹ</span>
                            </div>
                          </td>
                          <td style="vertical-align: top;">
                            <h3 style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #2563eb; margin: 0 0 4px 0;">
                              Appointment Details
                            </h3>
                            <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; line-height: 1.5; color: #1e40af; margin: 0;">
                              Review the details below and manage the appointment from your dashboard.
                            </p>
                          </td>
                        </tr>
                      </table>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
          </table>
    """
    
    # Appointment Details Table
    details_rows = []
    
    # Patient Name row
    details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Patient
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {patient_name}
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    # Date & Time row
    details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Date & Time
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {appointment_date}<br>
                  <span style="font-size: 14px; font-weight: 500; color: #64748b;">{time_formatted}</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    # Service row
    if service_name:
        details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Service
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {service_name}
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    # Location row
    if location_name:
        details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Location
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {location_name}
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    # Contact Info row (last, no border-bottom)
    contact_info_parts = []
    if patient_phone:
        contact_info_parts.append(f"Phone: {patient_phone}")
    if patient_email:
        contact_info_parts.append(f"Email: {patient_email}")
    
    if contact_info_parts:
        details_rows.append(f"""
        <tr>
          <td style="padding: 16px 24px;">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
              <tr>
                <td style="width: 40%; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; color: #64748b; vertical-align: top;">
                  Contact
                </td>
                <td style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #1a1a2e; text-align: right;">
                  {'<br>'.join(contact_info_parts)}
                </td>
              </tr>
            </table>
          </td>
        </tr>
    """)
    
    details_table_html = f"""
          <!-- Appointment Details Table -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
            <tr>
              <td class="mobile-padding" style="padding: 0 40px;">
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden;">
                  <!-- Table Header -->
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                    <tr>
                      <td style="background: linear-gradient(90deg, #6366f1 0%, #3b82f6 100%); padding: 16px 24px; border-bottom: 1px solid #e2e8f0;">
                        <h3 style="font-family: Georgia, 'Times New Roman', Times, serif; font-size: 20px; font-weight: 300; color: #ffffff; margin: 0;">
                          Appointment Summary
                        </h3>
                      </td>
                    </tr>
                  </table>
                  <!-- Table Rows -->
                  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                    {''.join(details_rows)}
                  </table>
                </table>
              </td>
            </tr>
          </table>
    """
    
    # Notes (if provided)
    notes_html = ""
    if notes:
        notes_html = f"""
          <!-- Notes -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 24px 0;">
            <tr>
              <td class="mobile-padding" style="padding: 0 40px;">
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background-color: #f8fafc; border-left: 4px solid #64748b; border-radius: 8px; padding: 20px;">
                  <tr>
                    <td>
                      <h3 style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #475569; margin: 0 0 8px 0;">
                        Notes
                      </h3>
                      <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; line-height: 1.5; color: #334155; margin: 0;">
                        {notes}
                      </p>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
          </table>
    """
    
    # Primary CTA Button
    cta_html = f"""
          <!-- Primary CTA Button -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 24px auto 32px;">
            <tr>
              <td style="background: linear-gradient(135deg, #6366f1 0%, #3b82f6 100%); border-radius: 8px; box-shadow: 0 4px 6px rgba(99, 102, 241, 0.2);">
                <a href="{appointment_link}" target="_blank" style="display: inline-block; padding: 14px 32px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; font-weight: 600; color: #ffffff; text-decoration: none; text-align: center;">
                  View Appointment in Dashboard
                </a>
              </td>
            </tr>
          </table>
    """
    
    # Assemble HTML
    content_html = header_html + content_body + status_card_html + details_table_html + notes_html + cta_html
    
    html_body = _build_email_base_template(
        content_html,
        practice_name=None,  # Provider email uses Xophie branding
        practice_address=None,
        practice_phone=None,
        is_provider_email=True,  # Provider email uses Xophie branding
    )
    
    # Plain text body
    text_parts = [
        f"Hi {provider_name.split()[0] if provider_name else 'there'},",
        "",
        "A new appointment has been scheduled in your calendar.",
        "",
        "APPOINTMENT SUMMARY",
        f"Patient: {patient_name}",
        f"Date: {appointment_date}",
        f"Time: {time_formatted}",
    ]
    
    if service_name:
        text_parts.append(f"Service: {service_name}")
    if location_name:
        text_parts.append(f"Location: {location_name}")
    if patient_phone:
        text_parts.append(f"Patient Phone: {patient_phone}")
    if patient_email:
        text_parts.append(f"Patient Email: {patient_email}")
    
    text_parts.append("")
    text_parts.append(f"View appointment: {appointment_link}")
    text_parts.append("")
    
    if notes:
        text_parts.append("NOTES")
        text_parts.append(notes)
        text_parts.append("")
    
    text_parts.append(f"This notification was sent by {COMPANY_NAME}.")
    
    text_body = "\n".join(text_parts)
    
    return (subject, html_body, text_body)


def build_verification_code_email(
    pin: str,
    context: str,
    practice_name: Optional[str] = None,
    patient_name: Optional[str] = None,
    appointment_date: Optional[str] = None,
    appointment_time: Optional[str] = None,
) -> Tuple[str, str, str]:
    """
    Build verification code email for patient appointment access.
    
    Args:
        pin: 6-digit verification code
        context: Context (e.g., 'appointment_view', 'patient_verify')
        practice_name: Optional practice/organization name
        patient_name: Optional patient name for personalization
        appointment_date: Optional appointment date for context
        appointment_time: Optional appointment time for context
    
    Returns:
        Tuple of (subject, html_body, text_body)
    """
    first_name = patient_name.split()[0] if patient_name else "there"
    org_name = practice_name or "Your Healthcare Provider"
    
    # Format time if provided
    time_formatted = ""
    if appointment_time:
        time_formatted = _format_time_for_email(appointment_time)
    
    # Subject
    subject = f"Your verification code: {pin}"
    
    # Build context message
    if context == "appointment_view":
        context_message = "Use this code to view your appointment details."
        if appointment_date and time_formatted:
            context_message = f"Use this code to view your appointment on {appointment_date} at {time_formatted}."
    elif context == "patient_verify":
        context_message = "Use this code to verify and update your patient information."
    else:
        context_message = "Use this code to verify your identity."
    
    # HTML Body
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="X-UA-Compatible" content="IE=edge">
  <title>Verification Code</title>
  <style>
    @media only screen and (max-width: 620px) {{
      .email-container {{
        width: 100% !important;
        max-width: 100% !important;
      }}
      .mobile-padding {{
        padding-left: 16px !important;
        padding-right: 16px !important;
      }}
      .code-box {{
        font-size: 28px !important;
        letter-spacing: 6px !important;
      }}
    }}
  </style>
</head>
<body style="margin: 0; padding: 0; background-color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;">
  <!-- Outer Container -->
  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background-color: #f8fafc;">
    <tr>
      <td align="center" style="padding: 40px 20px;">
        <!-- Main Email Container (600px) -->
        <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="600" class="email-container" style="max-width: 600px; background-color: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 6px rgba(0, 0, 0, 0.05);">
          
          <!-- Header -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td style="background: linear-gradient(135deg, #eff6ff 0%, #f0fdfa 100%); padding: 40px; text-align: center; border-bottom: 1px solid #e2e8f0;">
                <!-- Icon Container -->
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 0 auto 16px;">
                  <tr>
                    <td style="width: 64px; height: 64px; background: linear-gradient(135deg, rgba(59, 130, 246, 0.1) 0%, rgba(20, 184, 166, 0.1) 100%); border-radius: 16px; text-align: center; vertical-align: middle;">
                      <span style="font-size: 32px;">🔐</span>
                    </td>
                  </tr>
                </table>
                <!-- Title -->
                <h1 style="font-family: Georgia, 'Times New Roman', Times, serif; font-size: 28px; font-weight: 300; line-height: 1.2; color: #1a1a2e; margin: 0;">
                  Your Verification Code
                </h1>
              </td>
            </tr>
          </table>
          
          <!-- Content Body -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td class="mobile-padding" style="padding: 32px 40px; text-align: center;">
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 16px; line-height: 1.6; color: #334155; margin: 0 0 24px 0;">
                  Hi {first_name}! {context_message}
                </p>
                
                <!-- Verification Code Box -->
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 24px auto;">
                  <tr>
                    <td class="code-box" style="background: linear-gradient(135deg, #3b82f6 0%, #14b8a6 100%); border-radius: 12px; padding: 24px 48px; font-family: 'SF Mono', 'Roboto Mono', Consolas, monospace; font-size: 36px; font-weight: 700; letter-spacing: 8px; color: #ffffff; text-align: center;">
                      {pin}
                    </td>
                  </tr>
                </table>
                
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; line-height: 1.5; color: #64748b; margin: 24px 0 0 0;">
                  This code expires in <strong>10 minutes</strong>.
                </p>
              </td>
            </tr>
          </table>
          
          <!-- Security Notice -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="margin: 0;">
            <tr>
              <td class="mobile-padding" style="padding: 0 40px 32px;">
                <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
                  <tr>
                    <td style="background-color: #fefce8; border-left: 4px solid #eab308; border-radius: 8px; padding: 16px;">
                      <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 13px; line-height: 1.5; color: #a16207; margin: 0;">
                        <strong>Security tip:</strong> Never share this code with anyone. Our staff will never ask for this code.
                      </p>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
          </table>
          
          <!-- Footer -->
          <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
            <tr>
              <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 24px 40px; text-align: center;">
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 14px; line-height: 1.5; color: #334155; margin: 0 0 8px 0;">
                  <strong>{org_name}</strong>
                </p>
                <p style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 11px; line-height: 1.4; color: #94a3b8; margin: 0;">
                  © 2026 {org_name}. All rights reserved. Powered by {COMPANY_NAME}.
                </p>
              </td>
            </tr>
          </table>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""
    
    # Plain text body
    text_parts = [
        f"Hi {first_name}!",
        "",
        context_message,
        "",
        f"Your verification code is: {pin}",
        "",
        "This code expires in 10 minutes.",
        "",
        "Security tip: Never share this code with anyone. Our staff will never ask for this code.",
        "",
        f"— {org_name}",
    ]
    
    text_body = "\n".join(text_parts)
    
    return (subject, html_body, text_body)
