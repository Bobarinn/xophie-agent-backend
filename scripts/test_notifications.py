#!/usr/bin/env python3
"""
Test script for Email and SMS notifications.

This script allows you to quickly test your email and SMS integration
without going through the full application flow.

Usage:
    python scripts/test_notifications.py --email test@example.com
    python scripts/test_notifications.py --sms +1234567890
    python scripts/test_notifications.py --email test@example.com --sms +1234567890
"""

import asyncio
import argparse
import sys
import os
from pathlib import Path

# Add parent directory to path to import app modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.utils.email import send_email, is_email_configured
from app.utils.sms import send_sms, is_sms_configured, normalize_phone_for_sms
from app.config import settings


async def test_email(to_email: str):
    """Test email sending."""
    print("=" * 60)
    print("📧 Testing Email Integration")
    print("=" * 60)
    
    if not is_email_configured():
        print("❌ Email not configured!")
        print("   Set RESEND_API_KEY environment variable")
        return False
    
    print(f"✅ Email service configured")
    print(f"   From: {settings.resend_from_email or 'Not set'}")
    print(f"   From Name: {settings.resend_from_name or 'Not set'}")
    print()
    
    subject = "Test Email from Dental App"
    html_body = """
    <html>
    <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            <h2 style="color: #2563eb;">Test Email</h2>
            <p>This is a test email from your Dental App notification system.</p>
            <p>If you received this email, your email integration is working correctly! ✅</p>
            <hr style="margin: 30px 0; border: none; border-top: 1px solid #ddd;">
            <p style="color: #666; font-size: 14px;">
                Sent via Resend API
            </p>
        </div>
    </body>
    </html>
    """
    
    text_body = """
Test Email

This is a test email from your Dental App notification system.

If you received this email, your email integration is working correctly! ✅

Sent via Resend API
    """
    
    print(f"Sending test email to: {to_email}")
    print("...")
    
    success, message, email_id = await send_email(
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )
    
    if success:
        print(f"✅ Email sent successfully!")
        print(f"   Email ID: {email_id}")
        print(f"   Message: {message}")
        return True
    else:
        print(f"❌ Email failed!")
        print(f"   Error: {message}")
        return False


async def test_sms(to_phone: str, from_phone: str = None):
    """Test SMS sending."""
    print("=" * 60)
    print("📱 Testing SMS Integration")
    print("=" * 60)
    
    if not is_sms_configured():
        print("❌ SMS not configured!")
        print("   Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN environment variables")
        return False
    
    print(f"✅ SMS service configured")
    print()
    
    # Normalize phone numbers
    normalized_to = normalize_phone_for_sms(to_phone)
    print(f"   To: {normalized_to}")
    
    if not from_phone:
        print("⚠️  No from_phone provided. SMS will fail if no default is configured.")
        print("   Provide --from-phone argument or set organization Twilio number")
        return False
    
    normalized_from = normalize_phone_for_sms(from_phone)
    print(f"   From: {normalized_from}")
    print()
    
    message = "Test SMS from Dental App. If you received this, your SMS integration is working! ✅"
    
    print(f"Sending test SMS...")
    print("...")
    
    success, sms_message, sms_sid = await send_sms(
        to_phone=normalized_to,
        message=message,
        from_phone=normalized_from,
    )
    
    if success:
        print(f"✅ SMS sent successfully!")
        print(f"   SMS SID: {sms_sid}")
        print(f"   Message: {sms_message}")
        return True
    else:
        print(f"❌ SMS failed!")
        print(f"   Error: {sms_message}")
        return False


async def test_appointment_email(to_email: str):
    """Test appointment confirmation email."""
    print("=" * 60)
    print("📧 Testing Appointment Confirmation Email")
    print("=" * 60)
    
    if not is_email_configured():
        print("❌ Email not configured!")
        return False
    
    from app.utils.email import send_appointment_confirmation_email
    
    print(f"Sending appointment confirmation email to: {to_email}")
    print("...")
    
    success, message, email_id = await send_appointment_confirmation_email(
        patient_email=to_email,
        patient_name="John Doe",
        appointment_id="test-123",
        appointment_date="2024-12-25",
        appointment_time="14:30:00",
        provider_name="Dr. Smith",
        service_name="Dental Cleaning",
        practice_name="Test Dental Practice",
        practice_address="123 Main St, City, State 12345",
        practice_phone="+1-555-123-4567",
    )
    
    if success:
        print(f"✅ Appointment email sent successfully!")
        print(f"   Email ID: {email_id}")
        return True
    else:
        print(f"❌ Appointment email failed!")
        print(f"   Error: {message}")
        return False


async def test_appointment_sms(to_phone: str, from_phone: str):
    """Test appointment confirmation SMS."""
    print("=" * 60)
    print("📱 Testing Appointment Confirmation SMS")
    print("=" * 60)
    
    if not is_sms_configured():
        print("❌ SMS not configured!")
        return False
    
    from app.utils.sms import send_appointment_confirmation_sms
    from app.utils.sms import get_twilio_client
    
    normalized_to = normalize_phone_for_sms(to_phone)
    normalized_from = normalize_phone_for_sms(from_phone)
    
    print(f"   To: {normalized_to}")
    print(f"   From: {normalized_from}")
    print()
    print(f"Sending appointment confirmation SMS...")
    print("...")
    
    success, sms_message, sms_sid = await send_appointment_confirmation_sms(
        patient_phone=normalized_to,
        patient_name="John Doe",
        appointment_id="test-123",
        appointment_date="2024-12-25",
        appointment_time="14:30:00",
        from_phone=normalized_from,
        provider_name="Dr. Smith",
        service_name="Dental Cleaning",
        practice_name="Test Dental Practice",
    )
    
    if success:
        print(f"✅ Appointment SMS sent successfully!")
        print(f"   SMS SID: {sms_sid}")
        print()
        
        # Check message status
        try:
            client = get_twilio_client()
            if client and sms_sid:
                msg = client.messages(sms_sid).fetch()
                print(f"📊 Message Status:")
                print(f"   Status: {msg.status}")
                print(f"   To: {msg.to}")
                print(f"   From: {msg.from_}")
                print(f"   Date Sent: {msg.date_sent}")
                if msg.error_code:
                    print(f"   ⚠️  Error Code: {msg.error_code}")
                    print(f"   ⚠️  Error Message: {msg.error_message}")
                if msg.status in ['queued', 'sending', 'sent']:
                    print(f"   ✅ Message is in transit")
                elif msg.status == 'delivered':
                    print(f"   ✅ Message delivered successfully!")
                elif msg.status in ['undelivered', 'failed']:
                    print(f"   ❌ Message delivery failed")
                    print(f"   💡 Troubleshooting steps:")
                    print(f"      1. Check if your Twilio account is on a TRIAL:")
                    print(f"         → Go to Twilio Console → Phone Numbers → Verified Caller IDs")
                    print(f"         → Add {normalized_to} as a verified number")
                    print(f"         → Trial accounts can ONLY send to verified numbers")
                    print(f"      2. Verify the 'from' number is a valid Twilio number:")
                    print(f"         → Go to Twilio Console → Phone Numbers")
                    print(f"         → Ensure {normalized_from} is listed and SMS-capable")
                    print(f"      3. Check Twilio Console → Messaging → Logs")
                    print(f"         → Look up SID: {sms_sid}")
                    print(f"         → See detailed error information")
                    print(f"      4. Error Code {msg.error_code} means:")
                    if msg.error_code == 30034:
                        print(f"         → A2P 10DLC Registration Required!")
                        print(f"         → US numbers require A2P 10DLC campaign registration")
                        print(f"         → This is a regulatory requirement for US SMS")
                        print(f"         → Solutions:")
                        print(f"           1. Register for A2P 10DLC:")
                        print(f"              https://console.twilio.com/us1/develop/sms/regulatory-compliance/a2p-onboarding")
                        print(f"           2. Use a Toll-Free number (no registration needed)")
                        print(f"           3. Use a Short Code (requires approval)")
                        print(f"           4. Send to non-US numbers (no A2P 10DLC needed)")
                    elif msg.error_code == 21608:
                        print(f"         → Unverified destination number (Trial account restriction)")
                    else:
                        print(f"         → Check Twilio docs for error code {msg.error_code}")
        except Exception as e:
            print(f"   ⚠️  Could not fetch message status: {e}")
        
        return True
    else:
        print(f"❌ Appointment SMS failed!")
        print(f"   Error: {sms_message}")
        return False


async def main():
    parser = argparse.ArgumentParser(
        description="Test Email and SMS notifications",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Test email only
  python scripts/test_notifications.py --email test@example.com
  
  # Test SMS only
  python scripts/test_notifications.py --sms +1234567890 --from-phone +1987654321
  
  # Test both
  python scripts/test_notifications.py --email test@example.com --sms +1234567890 --from-phone +1987654321
  
  # Test appointment notifications
  python scripts/test_notifications.py --appointment-email test@example.com
  python scripts/test_notifications.py --appointment-sms +1234567890 --from-phone +1987654321
        """
    )
    
    parser.add_argument(
        "--email",
        type=str,
        help="Email address to send test email to",
    )
    
    parser.add_argument(
        "--sms",
        type=str,
        help="Phone number to send test SMS to (E.164 format: +1234567890)",
    )
    
    parser.add_argument(
        "--from-phone",
        type=str,
        help="Twilio phone number to send SMS from (E.164 format)",
    )
    
    parser.add_argument(
        "--appointment-email",
        type=str,
        help="Email address to send appointment confirmation email to",
    )
    
    parser.add_argument(
        "--appointment-sms",
        type=str,
        help="Phone number to send appointment confirmation SMS to",
    )
    
    args = parser.parse_args()
    
    if not any([
        args.email,
        args.sms,
        args.appointment_email,
        args.appointment_sms,
    ]):
        parser.print_help()
        print("\n❌ No test specified. Use --email, --sms, --appointment-email, or --appointment-sms")
        sys.exit(1)
    
    results = []
    
    # Test basic email
    if args.email:
        result = await test_email(args.email)
        results.append(("Email", result))
        print()
    
    # Test basic SMS
    if args.sms:
        result = await test_sms(args.sms, args.from_phone)
        results.append(("SMS", result))
        print()
    
    # Test appointment email
    if args.appointment_email:
        result = await test_appointment_email(args.appointment_email)
        results.append(("Appointment Email", result))
        print()
    
    # Test appointment SMS
    if args.appointment_sms:
        if not args.from_phone:
            print("❌ --from-phone is required for appointment SMS")
            results.append(("Appointment SMS", False))
        else:
            result = await test_appointment_sms(args.appointment_sms, args.from_phone)
            results.append(("Appointment SMS", result))
        print()
    
    # Summary
    print("=" * 60)
    print("📊 Test Summary")
    print("=" * 60)
    for test_name, success in results:
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} - {test_name}")
    
    all_passed = all(result for _, result in results)
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    asyncio.run(main())
