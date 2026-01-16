"""API Key authentication for service-to-service endpoints."""
import hmac
from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader
from app.config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_agent_api_key(api_key: str | None = Security(api_key_header)) -> bool:
    """
    Verify API key for agent service-to-service authentication.
    
    This dependency should be used on endpoints that are called by the LiveKit agent
    service. The API key is passed in the X-API-Key header.
    
    Args:
        api_key: API key from X-API-Key header
    
    Returns:
        True if valid
    
    Raises:
        HTTPException: If API key is missing or invalid
    """
    # If no API key configured, allow (development mode)
    # In production, you should always require an API key
    if not settings.agent_api_key:
        # Log warning in development
        import warnings
        warnings.warn(
            "AGENT_API_KEY not set - API key authentication is disabled. "
            "This should only be used in development.",
            UserWarning
        )
        return True
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key. Provide X-API-Key header.",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    
    # Use constant-time comparison to prevent timing attacks
    if not hmac.compare_digest(api_key, settings.agent_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    
    return True




