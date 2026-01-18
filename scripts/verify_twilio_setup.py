#!/usr/bin/env python3
"""
Verify Twilio setup and check account status.

This script helps diagnose Twilio SMS issues by checking:
- Account status (trial vs paid)
- Phone number capabilities
- Verified numbers (for trial accounts)
"""

import os
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings
from app.utils.sms import get_twilio_client


def check_twilio_setup():
    """Check Twilio account and phone number setup."""
    print("=" * 60)
    print("🔍 Twilio Setup Verification")
    print("=" * 60)
    print()
    
    # Check credentials
    if not settings.twilio_account_sid:
        print("❌ TWILIO_ACCOUNT_SID not set")
        return False
    
    if not settings.twilio_auth_token:
        print("❌ TWILIO_AUTH_TOKEN not set")
        return False
    
    print("✅ Twilio credentials configured")
    print()
    
    # Get client
    client = get_twilio_client()
    if not client:
        print("❌ Failed to initialize Twilio client")
        return False
    
    try:
        # Check account status
        account = client.api.accounts(settings.twilio_account_sid).fetch()
        print(f"📊 Account Information:")
        print(f"   Account SID: {account.sid}")
        print(f"   Account Name: {account.friendly_name}")
        print(f"   Status: {account.status}")
        
        # Check if trial account
        is_trial = account.type == "Trial"
        if is_trial:
            print(f"   ⚠️  TRIAL ACCOUNT - Can only send to verified numbers!")
        else:
            print(f"   ✅ Paid account - Can send to any number")
        print()
        
        # List phone numbers
        print(f"📱 Your Twilio Phone Numbers:")
        phone_numbers = client.incoming_phone_numbers.list(limit=20)
        
        if not phone_numbers:
            print("   ⚠️  No phone numbers found")
            print("   → Purchase a number in Twilio Console")
        else:
            for num in phone_numbers:
                capabilities = num.capabilities
                sms_enabled = capabilities.get('sms', False)
                voice_enabled = capabilities.get('voice', False)
                
                status_icon = "✅" if sms_enabled else "❌"
                print(f"   {status_icon} {num.phone_number}")
                print(f"      SMS: {'Enabled' if sms_enabled else 'Disabled'}")
                print(f"      Voice: {'Enabled' if voice_enabled else 'Disabled'}")
        print()
        
        # Check verified numbers (for trial accounts)
        if is_trial:
            print(f"✅ Verified Numbers (Trial accounts can only send to these):")
            try:
                # Note: This API might require different permissions
                # For now, direct user to console
                print(f"   → Check in Twilio Console:")
                print(f"      Phone Numbers → Verified Caller IDs")
                print(f"   → Add recipient numbers there to test SMS")
            except Exception as e:
                print(f"   ⚠️  Could not fetch verified numbers: {e}")
                print(f"   → Check Twilio Console manually")
            print()
        
        # Summary
        print("=" * 60)
        print("📋 Summary")
        print("=" * 60)
        if is_trial:
            print("⚠️  You're on a TRIAL account")
            print("   → You can ONLY send SMS to verified numbers")
            print("   → Verify numbers in: Twilio Console → Verified Caller IDs")
            print("   → Or upgrade to a paid account")
        else:
            print("✅ You're on a paid account")
            print("   → You can send SMS to any valid number")
        
        if phone_numbers:
            sms_numbers = [n for n in phone_numbers if n.capabilities.get('sms', False)]
            if sms_numbers:
                print(f"✅ You have {len(sms_numbers)} SMS-capable number(s)")
            else:
                print("⚠️  No SMS-capable numbers found")
                print("   → Enable SMS on your numbers in Twilio Console")
        else:
            print("⚠️  No phone numbers found")
            print("   → Purchase a number in Twilio Console")
        
        return True
        
    except Exception as e:
        print(f"❌ Error checking Twilio setup: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    check_twilio_setup()
