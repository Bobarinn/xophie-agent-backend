"""Health check and user info routes."""
from fastapi import APIRouter, Depends, HTTPException, status
from app.auth.deps import get_current_user_context, UserContext
from app.schemas.health import HealthResponse, MeResponse
from app.supabase.client import get_user_scoped_client

router = APIRouter(prefix="", tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(ok=True)


@router.get("/me", response_model=MeResponse)
async def get_current_user_info(user: UserContext = Depends(get_current_user_context)):
    """
    Get current user profile with organization info.
    
    If profile doesn't exist, returns a response indicating profile needs to be created.
    Call POST /users/profile first to create the profile.
    """
    # Get user profile and organization info in the same context
    async with get_user_scoped_client(user.access_token) as client:
        profiles = await client.select(
            "profiles",
            filters={"id": user.user_id},
            select="id,full_name,role,avatar_url,email,organization_id",
        )

        if not profiles:
            # Profile doesn't exist - return a response indicating this
            # Note: This shouldn't happen with get_current_user_context, but handle gracefully
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Profile not found. Please create your profile first by calling POST /users/profile",
            )

        profile = profiles[0]
        org_id = profile.get("organization_id")

        # Get organization name if org exists
        org_name = None
        if org_id:
            orgs = await client.select(
                "organizations",
                filters={"organization_id": org_id},
                select="name",
            )
            if orgs:
                org_name = orgs[0].get("name")

    return MeResponse(
        user_id=str(user.user_id),
        organization_id=str(org_id) if org_id else None,
        role=user.role,
        full_name=profile.get("full_name"),
        email=profile.get("email"),
        avatar_url=profile.get("avatar_url"),
        organization_name=org_name,
    )

