"""
In-memory cache with TTL for API response caching.

This cache works with WebSocket real-time updates:
1. GET endpoints use cache for performance
2. POST/PATCH/DELETE endpoints invalidate cache AND broadcast WebSocket events
3. Frontend receives WebSocket event and can refetch (cache will be fresh)

Pattern: Cache-aside with write-through invalidation
"""
import asyncio
import fnmatch
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional, Any, Callable, List
from functools import wraps

logger = logging.getLogger(__name__)


# =============================================================================
# CACHE CONFIGURATION
# =============================================================================

# Default TTLs for different entity types (in seconds)
CACHE_TTL = {
    "default": 60,           # 1 minute default
    "organization": 600,     # 10 minutes - rarely changes
    "locations": 600,        # 10 minutes
    "user_location_access": 300,
    "agents": 300,           # 5 minutes
    "providers": 300,        # 5 minutes
    "patients": 120,         # 2 minutes - may change more frequently
    "appointments": 60,      # 1 minute - frequently accessed/changed
    "calls": 60,             # 1 minute
    "phone_numbers": 600,    # 10 minutes - rarely changes
    "users": 300,            # 5 minutes
    "knowledge_base": 300,   # 5 minutes
    "analytics": 300,        # 5 minutes
}


class CacheEntry:
    """Cache entry with TTL."""
    
    def __init__(self, value: Any, ttl_seconds: int = 60):
        self.value = value
        self.created_at = datetime.utcnow()
        self.ttl = timedelta(seconds=ttl_seconds)
    
    def is_expired(self) -> bool:
        """Check if cache entry has expired."""
        return datetime.utcnow() - self.created_at > self.ttl


class SimpleCache:
    """Thread-safe in-memory cache with TTL and pattern-based invalidation."""
    
    def __init__(self):
        self._cache: Dict[str, CacheEntry] = {}
        self._lock = asyncio.Lock()
    
    async def get(self, key: str) -> Optional[Any]:
        """Get value from cache if not expired."""
        async with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            
            if entry.is_expired():
                del self._cache[key]
                return None
            
            return entry.value
    
    async def set(self, key: str, value: Any, ttl_seconds: int = 60) -> None:
        """Set value in cache with TTL."""
        async with self._lock:
            self._cache[key] = CacheEntry(value, ttl_seconds)
    
    async def delete(self, key: str) -> None:
        """Delete key from cache."""
        async with self._lock:
            self._cache.pop(key, None)
    
    async def delete_pattern(self, pattern: str) -> int:
        """
        Delete all keys matching a glob pattern.
        
        Args:
            pattern: Glob pattern (e.g., "agents:org123:*" or "*:org123:*")
        
        Returns:
            Number of keys deleted
        """
        async with self._lock:
            keys_to_delete = [
                key for key in self._cache.keys()
                if fnmatch.fnmatch(key, pattern)
            ]
            for key in keys_to_delete:
                del self._cache[key]
            
            if keys_to_delete:
                logger.debug(f"Cache invalidated {len(keys_to_delete)} keys matching '{pattern}'")
            
            return len(keys_to_delete)
    
    async def delete_many(self, keys: List[str]) -> int:
        """Delete multiple specific keys."""
        async with self._lock:
            deleted = 0
            for key in keys:
                if key in self._cache:
                    del self._cache[key]
                    deleted += 1
            return deleted
    
    async def clear(self) -> None:
        """Clear all cache entries."""
        async with self._lock:
            count = len(self._cache)
            self._cache.clear()
            logger.debug(f"Cache cleared: {count} entries removed")
    
    async def cleanup_expired(self) -> int:
        """Remove expired entries (call periodically). Returns count of removed entries."""
        async with self._lock:
            expired_keys = [
                key for key, entry in self._cache.items()
                if entry.is_expired()
            ]
            for key in expired_keys:
                del self._cache[key]
            return len(expired_keys)
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        async with self._lock:
            total = len(self._cache)
            expired = sum(1 for e in self._cache.values() if e.is_expired())
            return {
                "total_entries": total,
                "expired_entries": expired,
                "active_entries": total - expired,
            }


# Global cache instance
_cache = SimpleCache()


# =============================================================================
# CACHE KEY HELPERS
# =============================================================================

def cache_key(*args, **kwargs) -> str:
    """Generate cache key from function arguments."""
    key_parts = [str(arg) for arg in args]
    key_parts.extend([f"{k}:{v}" for k, v in sorted(kwargs.items())])
    return "|".join(key_parts)


def entity_cache_key(
    entity_type: str,
    org_id: str,
    entity_id: Optional[str] = None,
    suffix: str = "",
    location_id: Optional[str] = None,
) -> str:
    """
    Generate standardized cache key for an entity.
    
    Format: {entity_type}:{org_id}:{location_id}:{entity_id}:{suffix}
    
    Examples:
        - "agents:org123:list" - list of agents for org
        - "agents:org123:agent456" - specific agent
        - "appointments:org123:list:2024-01-15" - appointments for date
    """
    parts = [entity_type, org_id]
    if location_id:
        parts.append(f"loc:{location_id}")
    if entity_id:
        parts.append(entity_id)
    if suffix:
        parts.append(suffix)
    return ":".join(parts)


# =============================================================================
# CACHE DECORATOR
# =============================================================================

def cached(ttl_seconds: int = 60, key_prefix: str = ""):
    """
    Decorator to cache async function results.
    
    Args:
        ttl_seconds: Time to live in seconds (default: 60)
        key_prefix: Optional prefix for cache key
    
    Example:
        @cached(ttl_seconds=300, key_prefix="agents")
        async def list_agents(org_id: str):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Generate cache key
            func_name = key_prefix or func.__name__
            key = f"{func_name}:{cache_key(*args, **kwargs)}"
            
            # Try to get from cache
            cached_value = await _cache.get(key)
            if cached_value is not None:
                logger.debug(f"Cache hit: {key}")
                return cached_value
            
            # Call function and cache result
            logger.debug(f"Cache miss: {key}")
            result = await func(*args, **kwargs)
            await _cache.set(key, result, ttl_seconds)
            return result
        
        return wrapper
    return decorator


# =============================================================================
# ENTITY-SPECIFIC CACHE INVALIDATION
# =============================================================================

async def invalidate_entity_cache(
    entity_type: str,
    org_id: str,
    entity_id: Optional[str] = None
) -> int:
    """
    Invalidate cache for an entity type in an organization.
    
    This should be called after any write operation (create/update/delete).
    The WebSocket broadcast happens separately in the router.
    
    Args:
        entity_type: Type of entity (e.g., "agents", "patients")
        org_id: Organization ID
        entity_id: Optional specific entity ID (if None, invalidates all for entity_type)
    
    Returns:
        Number of cache entries invalidated
    
    Example:
        # After creating/updating/deleting an agent:
        await invalidate_entity_cache("agents", org_id)
        # WebSocket broadcast happens in router
    """
    if entity_id:
        # Invalidate specific entity and list caches
        patterns = [
            f"{entity_type}:{org_id}:{entity_id}*",  # Specific entity
            f"{entity_type}:{org_id}:list*",          # List caches
            f"*{entity_type}*{org_id}*",              # Any related cache
        ]
    else:
        # Invalidate all caches for this entity type in org
        patterns = [
            f"{entity_type}:{org_id}:*",
            f"*{entity_type}*{org_id}*",
        ]
    
    total_deleted = 0
    for pattern in patterns:
        deleted = await _cache.delete_pattern(pattern)
        total_deleted += deleted
    
    if total_deleted > 0:
        logger.info(f"Cache invalidated for {entity_type} in org {org_id}: {total_deleted} entries")
    
    return total_deleted


# Convenience functions for common entity types
async def invalidate_agents_cache(org_id: str, agent_id: Optional[str] = None) -> int:
    """Invalidate agents cache for an organization."""
    return await invalidate_entity_cache("agents", org_id, agent_id)


async def invalidate_providers_cache(org_id: str, provider_id: Optional[str] = None) -> int:
    """Invalidate providers cache for an organization."""
    return await invalidate_entity_cache("providers", org_id, provider_id)


async def invalidate_patients_cache(org_id: str, patient_id: Optional[str] = None) -> int:
    """Invalidate patients cache for an organization."""
    return await invalidate_entity_cache("patients", org_id, patient_id)


async def invalidate_appointments_cache(org_id: str, appointment_id: Optional[str] = None) -> int:
    """Invalidate appointments cache for an organization."""
    return await invalidate_entity_cache("appointments", org_id, appointment_id)


async def invalidate_calls_cache(org_id: str, call_id: Optional[str] = None) -> int:
    """Invalidate calls cache for an organization."""
    return await invalidate_entity_cache("calls", org_id, call_id)


async def invalidate_phone_numbers_cache(org_id: str, phone_number_id: Optional[str] = None) -> int:
    """Invalidate phone numbers cache for an organization."""
    return await invalidate_entity_cache("phone_numbers", org_id, phone_number_id)


async def invalidate_users_cache(org_id: str, user_id: Optional[str] = None) -> int:
    """Invalidate users cache for an organization."""
    return await invalidate_entity_cache("users", org_id, user_id)


async def invalidate_knowledge_base_cache(org_id: str, document_id: Optional[str] = None) -> int:
    """Invalidate knowledge base cache for an organization."""
    return await invalidate_entity_cache("knowledge_base", org_id, document_id)


async def invalidate_organization_cache(org_id: str) -> int:
    """Invalidate organization cache."""
    return await invalidate_entity_cache("organization", org_id)


async def invalidate_analytics_cache(org_id: str, period: Optional[str] = None) -> int:
    """Invalidate analytics cache for an organization."""
    if period:
        return await _cache.delete_pattern(f"*analytics*{org_id}*{period}*")
    return await invalidate_entity_cache("analytics", org_id)
