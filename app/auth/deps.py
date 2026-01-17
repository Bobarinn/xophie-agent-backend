"""FastAPI dependencies for authentication and authorization."""
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import List, Optional
import httpx
from app.auth.jwt import verify_jwt
from app.config import settings
from app.rbac.roles import has_permission
from pydantic import BaseModel


security = HTTPBearer(auto_error=False)


class UserContext(BaseModel):
    """User context attached to authenticated requests."""

    user_id: str
    organization_id: Optional[str]
    role: str
    default_location_id: Optional[str] = None
    access_token: str  # For making Supabase requests


async def get_current_user_context(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> UserContext:
    """
    Verify JWT and load user profile to create UserContext.

    This dependency:
    1. Verifies JWT signature using Supabase JWKS
    2. Extracts user_id from token
    3. Loads profile from Supabase to get organization_id and role
    4. Returns UserContext for use in endpoints
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header. Please provide a Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    token = credentials.credentials

    try:
        # Verify JWT
        payload = await verify_jwt(token)
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing user ID",
            )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired. Please refresh your token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Load profile from Supabase
    async with httpx.AsyncClient() as client:
        profile_url = f"{settings.supabase_url}/rest/v1/profiles"
        headers = {
            "apikey": settings.supabase_anon_key,
            "Authorization": f"Bearer {token}",
            "Prefer": "return=representation",
        }
        params = {"id": f"eq.{user_id}", "select": "id,organization_id,role,default_location_id"}

        response = await client.get(profile_url, headers=headers, params=params)
        response.raise_for_status()

        profiles = response.json()
        if not profiles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Profile not found",
            )

        profile = profiles[0]
        organization_id = profile.get("organization_id")
        role = profile.get("role", "receptionist")
        default_location_id = profile.get("default_location_id")

    return UserContext(
        user_id=user_id,
        organization_id=organization_id,
        role=role,
        default_location_id=str(default_location_id) if default_location_id else None,
        access_token=token,
    )


def require_permissions(*required_permissions: str):
    """
    Dependency factory for requiring specific permissions.

    Usage:
        @router.get("/agents")
        async def list_agents(
            user: UserContext = Depends(get_current_user_context),
            _: None = Depends(require_permissions("agent:read"))
        ):
            ...
    """

    async def permission_checker(
        user: UserContext = Depends(get_current_user_context),
    ) -> None:
        """Check if user has required permissions."""
        for perm in required_permissions:
            if not has_permission(user.role, perm):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Insufficient permissions. Required: {required_permissions}",
                )

    return permission_checker


async def get_current_user_without_profile(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> tuple[str, str]:
    """
    Verify JWT and extract user_id and token, but don't require profile to exist.
    
    Returns:
        Tuple of (user_id, access_token)
    
    Use this for endpoints that can work without a profile (like profile creation).
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header. Please provide a Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    token = credentials.credentials

    try:
        # Verify JWT
        payload = await verify_jwt(token)
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing user ID",
            )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired. Please refresh your token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return (user_id, token)

