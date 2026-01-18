#!/usr/bin/env python3
"""
Check if a phone number is valid and SMS-capable using Twilio Lookup API.

This helps diagnose why SMS might not be delivered.
"""

import os
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings
from app.utils.sms import get_twilio_client, normalize_phone_for_sms


def check_phone_number(phone_number: str):
    """Check phone number validity and capabilities."""
    print("=" * 60)
    print("🔍 Phone Number Check")
    print("=" * 60)
    print()
    
    normalized = normalize_phone_for_sms(phone_number)
    print(f"Original: {phone_number}")
    print(f"Normalized: {normalized}")
    print()
    
    client = get_twilio_client()
    if not client:
        print("❌ Failed to initialize Twilio client")
        return False
    
    try:
        # Use Twilio Lookup API to check number
        print("Checking number with Twilio Lookup API...")
        lookup = client.lookups.v2.phone_numbers(normalized).fetch()
        
        print(f"✅ Number Information:")
        print(f"   Phone Number: {lookup.phone_number}")
        print(f"   Country Code: {lookup.country_code}")
        print(f"   National Format: {lookup.national_format}")
        
        # Check if number can receive SMS
        # Note: Lookup API doesn't directly tell us SMS capability
        # But we can check carrier info
        if hasattr(lookup, 'carrier'):
            carrier = lookup.carrier
            print(f"   Carrier: {carrier.get('name', 'Unknown')}")
            print(f"   Type: {carrier.get('type', 'Unknown')}")
        
        print()
        print("💡 Note: Twilio Lookup doesn't confirm SMS capability")
        print("   If messages aren't delivered, try:")
        print("   1. Verify the number is a mobile number (not landline)")
        print("   2. Check if the carrier blocks messages")
        print("   3. Try sending to a different number to test")
        
        return True
        
    except Exception as e:
        error_msg = str(e)
        print(f"❌ Error checking number: {error_msg}")
        
        if "not found" in error_msg.lower() or "invalid" in error_msg.lower():
            print()
            print("💡 This number may be invalid or not found")
            print("   → Verify the number is correct")
            print("   → Ensure it includes country code (+1 for US)")
        elif "unauthorized" in error_msg.lower():
            print()
            print("💡 Twilio Lookup API may not be enabled")
            print("   → This is optional, but helps verify numbers")
            print("   → Your SMS should still work without it")
        
        return False


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Check phone number validity")
    parser.add_argument("phone", type=str, help="Phone number to check (E.164 format)")
    args = parser.parse_args()
    
    check_phone_number(args.phone)
