"""Location access control utilities."""
from typing import List, Optional, Dict, Any
from uuid import UUID
from fastapi import HTTPException, status
from app.auth.deps import UserContext


async def get_accessible_location_ids(
    user: UserContext,
    client,
) -> Optional[List[str]]:
    """
    Get list of location IDs the user can access.

    Returns:
        - None: User has access to ALL locations (owner/admin)
        - List[str]: User has access to specific locations
    """
    if user.role in {"owner", "admin"}:
        return None

    assignments = await client.select(
        "user_location_access",
        filters={"user_id": user.user_id},
    )

    if not assignments:
        return []

    return [str(a["location_id"]) for a in assignments]


async def ensure_location_access(
    user: UserContext,
    client,
    location_id: str,
) -> None:
    """Raise if user cannot access a specific location."""
    accessible = await get_accessible_location_ids(user, client)
    if accessible is None:
        return
    if location_id not in accessible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for this location",
        )


async def build_location_filters(
    user: UserContext,
    client,
    requested_location_id: Optional[str],
) -> Dict[str, Any]:
    """
    Build location filters for queries.

    - Owners/Admins: No filter unless a specific location is requested.
    - Others: Filter to assigned locations, or error if none.
    """
    if requested_location_id:
        await ensure_location_access(user, client, requested_location_id)
        return {"location_id": requested_location_id}

    accessible = await get_accessible_location_ids(user, client)
    if accessible is None:
        return {}
    if not accessible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User has no location access assigned",
        )
    if len(accessible) == 1:
        return {"location_id": accessible[0]}
    return {"location_id": accessible}

