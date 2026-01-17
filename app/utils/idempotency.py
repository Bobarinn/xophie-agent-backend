"""
Idempotency utilities for preventing duplicate requests.

This module provides idempotency key storage and checking using Redis/in-memory cache.
Idempotency keys are stored with a TTL and return cached responses for duplicate requests.
"""
import hashlib
import logging
from typing import Optional, Any, Dict, Tuple
from datetime import datetime, timedelta
from app.utils.cache import _cache

logger = logging.getLogger(__name__)

# TTL for idempotency keys (24 hours)
IDEMPOTENCY_KEY_TTL_SECONDS = 86400


def generate_idempotency_key(*args) -> str:
    """
    Generate a 32-character idempotency key from provided arguments.
    
    Uses SHA256 hash truncated to 32 characters.
    
    Example:
        key = generate_idempotency_key(org_id, patient_id, provider_id, date, time, service_type_id)
    """
    # Concatenate all args with colons, converting to strings
    key_input = ":".join(str(arg) for arg in args if arg is not None)
    return hashlib.sha256(key_input.encode()).hexdigest()[:32]


async def check_idempotency_key(
    key: str,
    namespace: str = "idempotency",
) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    Check if an idempotency key exists and return cached response if so.
    
    Args:
        key: The idempotency key to check
        namespace: Cache namespace prefix
    
    Returns:
        Tuple of (exists: bool, cached_response: Optional[dict])
    """
    cache_key = f"{namespace}:{key}"
    
    try:
        cached_data = await _cache.get(cache_key)
        if cached_data is not None:
            logger.info(f"Idempotency key hit: {key}")
            return (True, cached_data)
    except Exception as e:
        logger.warning(f"Error checking idempotency key {key}: {e}")
    
    return (False, None)


async def store_idempotency_key(
    key: str,
    response_data: Dict[str, Any],
    namespace: str = "idempotency",
    ttl_seconds: int = IDEMPOTENCY_KEY_TTL_SECONDS,
) -> bool:
    """
    Store an idempotency key with its response data.
    
    Args:
        key: The idempotency key
        response_data: The response to cache
        namespace: Cache namespace prefix
        ttl_seconds: Time to live in seconds
    
    Returns:
        True if stored successfully, False otherwise
    """
    cache_key = f"{namespace}:{key}"
    
    try:
        await _cache.set(cache_key, response_data, ttl_seconds)
        logger.debug(f"Stored idempotency key: {key}")
        return True
    except Exception as e:
        logger.warning(f"Error storing idempotency key {key}: {e}")
        return False


async def delete_idempotency_key(
    key: str,
    namespace: str = "idempotency",
) -> bool:
    """
    Delete an idempotency key (useful for testing or manual cleanup).
    
    Args:
        key: The idempotency key to delete
        namespace: Cache namespace prefix
    
    Returns:
        True if deleted successfully, False otherwise
    """
    cache_key = f"{namespace}:{key}"
    
    try:
        await _cache.delete(cache_key)
        return True
    except Exception as e:
        logger.warning(f"Error deleting idempotency key {key}: {e}")
        return False


# =============================================================================
# ENDPOINT-SPECIFIC KEY GENERATORS
# =============================================================================

def generate_appointment_idempotency_key(
    organization_id: str,
    patient_id: str,
    provider_id: str,
    appointment_date: str,
    appointment_time: str,
    service_type_id: str,
    call_id: Optional[str] = None,
) -> str:
    """
    Generate idempotency key for appointment creation.
    
    Key formula: sha256(org_id:patient_id:provider_id:date:time:service_type_id:call_id)[:32]
    """
    return generate_idempotency_key(
        organization_id,
        patient_id,
        provider_id,
        appointment_date,
        appointment_time,
        service_type_id,
        call_id,
    )


def generate_call_idempotency_key(
    agent_id: str,
    organization_id: str,
    room_name: str,
) -> str:
    """
    Generate idempotency key for call creation.
    
    Key formula: sha256(agent_id:organization_id:room_name)[:32]
    """
    return generate_idempotency_key(agent_id, organization_id, room_name)


def generate_transcript_idempotency_key(
    room_name: str,
    agent_id: str,
    call_ended_at: str,
) -> str:
    """
    Generate idempotency key for transcript saving.
    
    Key formula: sha256(room_name:agent_id:call_ended_at[:16])[:32]
    """
    # Truncate call_ended_at to first 16 chars to avoid microsecond differences
    call_ended_truncated = call_ended_at[:16] if call_ended_at else ""
    return generate_idempotency_key(room_name, agent_id, call_ended_truncated)


def generate_patient_idempotency_key(
    organization_id: str,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    full_name: Optional[str] = None,
    date_of_birth: Optional[str] = None,
) -> str:
    """
    Generate idempotency key for patient creation/update.
    
    Priority order:
    1. Phone match
    2. Email match
    3. Name + DOB match
    
    Key formula: sha256(org_id:phone|email|name+dob)[:32]
    """
    if phone:
        return generate_idempotency_key(organization_id, "phone", phone)
    elif email:
        return generate_idempotency_key(organization_id, "email", email)
    elif full_name and date_of_birth:
        return generate_idempotency_key(organization_id, "name_dob", full_name, date_of_birth)
    else:
        # Fallback - use whatever is provided
        return generate_idempotency_key(organization_id, phone, email, full_name, date_of_birth)

