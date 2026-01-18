"""
Verification utilities for PIN generation, hashing, and validation.
Supports both SMS and email-based verification.
"""
import secrets
import hashlib
import logging
import re
from datetime import datetime, timedelta
from typing import Optional, Tuple
from uuid import UUID

from app.supabase.client import get_admin_scoped_client
from app.utils.sms import send_sms, normalize_phone_for_sms, is_sms_configured

logger = logging.getLogger(__name__)

# PIN configuration
PIN_LENGTH = 6
PIN_EXPIRY_MINUTES = 10
MAX_ATTEMPTS_PER_HOUR = 5

# Email verification table
EMAIL_VERIFICATION_TABLE = "email_verification_codes"


def generate_pin() -> str:
    """Generate a random 6-digit PIN."""
    return f"{secrets.randbelow(900000) + 100000:06d}"


def hash_pin(pin: str, salt: Optional[str] = None) -> Tuple[str, str]:
    """
    Hash a PIN using SHA256 with salt.
    
    Returns:
        Tuple of (hash, salt)
    """
    if salt is None:
        salt = secrets.token_hex(16)
    
    # Combine PIN and salt
    combined = f"{pin}:{salt}"
    hash_value = hashlib.sha256(combined.encode()).hexdigest()
    
    return hash_value, salt


def verify_pin(pin: str, stored_hash: str, salt: str) -> bool:
    """Verify a PIN against stored hash and salt."""
    combined = f"{pin}:{salt}"
    hash_value = hashlib.sha256(combined.encode()).hexdigest()
    return hash_value == stored_hash


async def create_verification_code(
    phone_number: str,
    context: str,
    entity_id: Optional[UUID] = None,
) -> Tuple[str, datetime]:
    """
    Create a verification code and store it in the database.
    
    Returns:
        Tuple of (pin, expires_at)
    """
    # Normalize phone number
    normalized_phone = normalize_phone_for_sms(phone_number)
    if not normalized_phone:
        raise ValueError("Invalid phone number format")
    
    # Generate PIN
    pin = generate_pin()
    pin_hash, salt = hash_pin(pin)
    
    # Calculate expiry
    expires_at = datetime.utcnow() + timedelta(minutes=PIN_EXPIRY_MINUTES)
    
    # Store in database
    async with get_admin_scoped_client() as client:
        # Check for existing unused codes and mark them as used
        existing = await client.select(
            "sms_verification_codes",
            filters={
                "phone_number": normalized_phone,
                "context": context,
            },
        )
        
        # Mark existing unused codes as used
        for code in existing:
            if not code.get("used_at") and code.get("expires_at") > datetime.utcnow():
                await client.update(
                    "sms_verification_codes",
                    {"id": code["id"]},
                    {"used_at": datetime.utcnow()},
                )
        
        # Insert new code
        await client.insert(
            "sms_verification_codes",
            {
                "phone_number": normalized_phone,
                "code_hash": f"{pin_hash}:{salt}",  # Store hash:salt together
                "context": context,
                "entity_id": str(entity_id) if entity_id else None,
                "expires_at": expires_at.isoformat(),
            },
        )
    
    logger.info(f"Created verification code for {normalized_phone} (context: {context})")
    return pin, expires_at


async def verify_verification_code(
    phone_number: str,
    code: str,
    context: str,
    entity_id: Optional[UUID] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Verify a PIN code.
    
    Returns:
        Tuple of (success, error_message)
    """
    # Normalize phone number
    normalized_phone = normalize_phone_for_sms(phone_number)
    if not normalized_phone:
        return False, "Invalid phone number format"
    
    async with get_admin_scoped_client() as client:
        # Find matching code
        filters = {
            "phone_number": normalized_phone,
            "context": context,
        }
        if entity_id:
            filters["entity_id"] = str(entity_id)
        
        codes = await client.select(
            "sms_verification_codes",
            filters=filters,
            order_by=[{"column": "created_at", "order": "desc"}],
            limit=1,
        )
        
        if not codes:
            return False, "Verification code not found"
        
        code_record = codes[0]
        
        # Check if already used
        if code_record.get("used_at"):
            return False, "Verification code already used"
        
        # Check if expired
        expires_at = datetime.fromisoformat(code_record["expires_at"].replace("Z", "+00:00"))
        if expires_at < datetime.utcnow():
            return False, "Verification code has expired"
        
        # Verify PIN
        stored_hash_salt = code_record["code_hash"]
        if ":" not in stored_hash_salt:
            return False, "Invalid code format in database"
        
        stored_hash, salt = stored_hash_salt.split(":", 1)
        if not verify_pin(code, stored_hash, salt):
            return False, "Invalid verification code"
        
        # Mark as used
        await client.update(
            "sms_verification_codes",
            {"id": code_record["id"]},
            {"used_at": datetime.utcnow().isoformat()},
        )
        
        logger.info(f"Verified code for {normalized_phone} (context: {context})")
        return True, None


async def send_verification_sms(
    phone_number: str,
    pin: str,
    context: str,
    from_phone: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Send verification PIN via SMS.
    
    Args:
        phone_number: Recipient phone number
        pin: Verification PIN
        context: Context (e.g., 'user_signup', 'patient_verify')
        from_phone: Sender phone number (optional, uses default if not provided)
    
    Returns:
        Tuple of (success, message)
    """
    if not is_sms_configured():
        return False, "SMS service not configured"
    
    # Build message based on context
    if context == "user_signup":
        message = f"Your verification code is: {pin}\n\nThis code expires in 10 minutes."
    elif context == "patient_verify":
        message = f"Your verification code is: {pin}\n\nUse this code to verify your appointment details."
    elif context == "user_invite":
        message = f"Your verification code is: {pin}\n\nUse this code to complete your account setup."
    else:
        message = f"Your verification code is: {pin}\n\nThis code expires in 10 minutes."
    
    # For now, we need a from_phone. In production, you might want to use a default org phone
    # or fetch from organization settings
    if not from_phone:
        # Try to get a default phone from settings or use a placeholder
        # This should be improved to fetch from organization settings
        return False, "No sender phone number configured"
    
    success, msg, _ = await send_sms(
        to_phone=phone_number,
        message=message,
        from_phone=from_phone,
    )
    
    return success, msg


# =============================================================================
# EMAIL-BASED VERIFICATION
# =============================================================================

def normalize_email(email: str) -> Optional[str]:
    """Normalize email address for consistent storage."""
    if not email:
        return None
    email = email.strip().lower()
    # Basic email validation
    if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", email):
        return None
    return email


async def create_email_verification_code(
    email: str,
    context: str,
    entity_id: Optional[UUID] = None,
) -> Tuple[str, datetime]:
    """
    Create a verification code for email and store it in the database.
    
    Args:
        email: Email address to verify
        context: Context (e.g., 'appointment_view', 'patient_verify')
        entity_id: Optional entity ID (e.g., appointment_id, patient_id)
    
    Returns:
        Tuple of (pin, expires_at)
    """
    # Normalize email
    normalized_email = normalize_email(email)
    if not normalized_email:
        raise ValueError("Invalid email format")
    
    # Generate PIN
    pin = generate_pin()
    pin_hash, salt = hash_pin(pin)
    
    # Calculate expiry
    expires_at = datetime.utcnow() + timedelta(minutes=PIN_EXPIRY_MINUTES)
    
    # Store in database
    async with get_admin_scoped_client() as client:
        # Check for existing unused codes and mark them as used
        existing = await client.select(
            EMAIL_VERIFICATION_TABLE,
            filters={
                "email": normalized_email,
                "context": context,
            },
        )
        
        # Mark existing unused codes as used (invalidate previous codes)
        for code in existing:
            if not code.get("used_at"):
                try:
                    await client.update(
                        EMAIL_VERIFICATION_TABLE,
                        {"id": code["id"]},
                        {"used_at": datetime.utcnow().isoformat()},
                    )
                except Exception:
                    pass  # Ignore errors when invalidating old codes
        
        # Insert new code
        await client.insert(
            EMAIL_VERIFICATION_TABLE,
            {
                "email": normalized_email,
                "code_hash": f"{pin_hash}:{salt}",
                "context": context,
                "entity_id": str(entity_id) if entity_id else None,
                "expires_at": expires_at.isoformat(),
            },
        )
    
    logger.info(f"Created email verification code for {normalized_email} (context: {context})")
    return pin, expires_at


async def verify_email_verification_code(
    email: str,
    code: str,
    context: str,
    entity_id: Optional[UUID] = None,
    mark_as_used: bool = True,
) -> Tuple[bool, Optional[str]]:
    """
    Verify an email verification code.
    
    Args:
        email: Email address
        code: Verification code entered by user
        context: Context (e.g., 'appointment_view', 'patient_verify')
        entity_id: Optional entity ID to match
        mark_as_used: Whether to mark the code as used after verification
    
    Returns:
        Tuple of (success, error_message)
    """
    # Normalize email
    normalized_email = normalize_email(email)
    if not normalized_email:
        return False, "Invalid email format"
    
    async with get_admin_scoped_client() as client:
        # Find matching code
        filters = {
            "email": normalized_email,
            "context": context,
        }
        if entity_id:
            filters["entity_id"] = str(entity_id)
        
        codes = await client.select(
            EMAIL_VERIFICATION_TABLE,
            filters=filters,
            order="created_at.desc",
            limit=1,
        )
        
        if not codes:
            return False, "Verification code not found"
        
        code_record = codes[0]
        
        # Check if already used
        if code_record.get("used_at"):
            return False, "Verification code already used"
        
        # Check if expired
        expires_str = code_record.get("expires_at", "")
        try:
            expires_at = datetime.fromisoformat(expires_str.replace("Z", "+00:00"))
            # Make comparison timezone-naive by removing tzinfo
            expires_at_naive = expires_at.replace(tzinfo=None)
            if expires_at_naive < datetime.utcnow():
                return False, "Verification code has expired"
        except (ValueError, TypeError) as e:
            logger.error(f"Failed to parse expiration date '{expires_str}': {e}")
            return False, "Invalid expiration date in database"
        
        # Verify PIN
        stored_hash_salt = code_record.get("code_hash", "")
        if ":" not in stored_hash_salt:
            return False, "Invalid code format in database"
        
        stored_hash, salt = stored_hash_salt.split(":", 1)
        if not verify_pin(code, stored_hash, salt):
            return False, "Invalid verification code"
        
        # Mark as used if requested
        if mark_as_used:
            await client.update(
                EMAIL_VERIFICATION_TABLE,
                {"id": code_record["id"]},
                {"used_at": datetime.utcnow().isoformat()},
            )
        
        logger.info(f"Verified email code for {normalized_email} (context: {context})")
        return True, None


async def send_verification_email(
    email: str,
    pin: str,
    context: str,
    practice_name: Optional[str] = None,
    patient_name: Optional[str] = None,
    appointment_date: Optional[str] = None,
    appointment_time: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Send verification PIN via email.
    
    Args:
        email: Recipient email address
        pin: Verification PIN
        context: Context (e.g., 'appointment_view', 'patient_verify')
        practice_name: Optional practice/organization name
        patient_name: Optional patient name for personalization
        appointment_date: Optional appointment date for context
        appointment_time: Optional appointment time for context
    
    Returns:
        Tuple of (success, message)
    """
    from app.utils.email import send_email, is_email_configured
    from app.utils.email_templates import build_verification_code_email
    
    if not is_email_configured():
        return False, "Email service not configured"
    
    # Build email content
    subject, html_body, text_body = build_verification_code_email(
        pin=pin,
        context=context,
        practice_name=practice_name,
        patient_name=patient_name,
        appointment_date=appointment_date,
        appointment_time=appointment_time,
    )
    
    # Send email
    success, message, _ = await send_email(
        to_email=email,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
        from_name=practice_name or "Xophie",
    )
    
    return success, message
