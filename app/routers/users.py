"""User management routes with caching and real-time updates."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from uuid import UUID
from app.auth.deps import (
    get_current_user_context,
    get_current_user_without_profile,
    UserContext,
    require_permissions,
)
from app.schemas.user import (
    UserInviteRequest,
    UserRoleUpdate,
    UserListResponse,
    ProfileCreate,
    ProfileResponse,
)
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit
from app.utils.pagination import PaginationParams, PaginatedResponse
from app.utils.websocket_manager import manager as ws_manager
from app.utils.s3 import upload_avatar_to_s3, delete_avatar_from_s3
from app.utils.cache import invalidate_users_cache
import httpx
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["users"])


@router.post("/profile", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_or_update_profile(
    data: ProfileCreate,
    user_info: tuple[str, str] = Depends(get_current_user_without_profile),
):
    """
    Create or update user profile.
    
    This endpoint can be called before onboarding to create the initial profile.
    If profile already exists, it will be updated.
    """
    user_id, access_token = user_info

    # Fetch user email from Supabase Auth
    user_email = None
    async with httpx.AsyncClient() as http_client:
        auth_url = f"{settings.supabase_url}/auth/v1/admin/users/{user_id}"
        headers = {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
        }
        try:
            response = await http_client.get(auth_url, headers=headers)
            if response.status_code == 200:
                auth_user = response.json()
                user_email = auth_user.get("email")
        except Exception:
            # If fetching fails, continue without email
            pass

    # Check if profile exists
    async with get_admin_scoped_client() as admin_client:
        existing_profiles = await admin_client.select(
            "profiles",
            filters={"id": user_id},
        )

        profile_data = {}
        if data.full_name:
            profile_data["full_name"] = data.full_name
        if data.avatar_url:
            profile_data["avatar_url"] = data.avatar_url
        if user_email:
            profile_data["email"] = user_email

        if existing_profiles:
            # Update existing profile
            if profile_data:
                updated_profiles = await admin_client.update(
                    "profiles",
                    {"id": user_id},
                    profile_data,
                )
                profile = updated_profiles[0] if updated_profiles else existing_profiles[0]
            else:
                profile = existing_profiles[0]
        else:
            # Create new profile with default role (owner if no org, receptionist if has org)
            # Since this is profile creation, user likely doesn't have org yet, so default to owner
            profile_insert_data = {
                "id": user_id,
                "role": "owner",  # Default role for new users
                **profile_data,
            }
            created = await admin_client.insert("profiles", profile_insert_data)
            profile = created[0]
            
            # Broadcast WebSocket event for profile creation (only if organization exists)
            if profile.get("organization_id"):
                await ws_manager.broadcast_event(
                    organization_id=str(profile["organization_id"]),
                    event_type="profile_created",
                    data={
                        "id": str(profile["id"]),
                        "full_name": profile.get("full_name"),
                        "role": profile.get("role", "owner"),
                        "email": profile.get("email"),
                        "avatar_url": profile.get("avatar_url"),
                    },
                    entity_type="profile",
                    entity_id=str(profile["id"]),
                )
        
        # Broadcast WebSocket event for profile update (if profile existed and was updated)
        if existing_profiles and profile_data and profile.get("organization_id"):
            org_id = str(profile["organization_id"])
            
            # Invalidate users cache
            await invalidate_users_cache(org_id, str(profile["id"]))
            
            await ws_manager.broadcast_event(
                organization_id=org_id,
                event_type="profile_updated",
                data={
                    "id": str(profile["id"]),
                    "full_name": profile.get("full_name"),
                    "role": profile.get("role", "owner"),
                    "email": profile.get("email"),
                    "avatar_url": profile.get("avatar_url"),
                    "changes": list(profile_data.keys()),
                },
                entity_type="profile",
                entity_id=str(profile["id"]),
            )

    return ProfileResponse(
        id=UUID(profile["id"]),
        organization_id=UUID(profile["organization_id"]) if profile.get("organization_id") else None,
        full_name=profile.get("full_name"),
        role=profile.get("role", "owner"),
        email=profile.get("email"),
        avatar_url=profile.get("avatar_url"),
        created_at=profile["created_at"],
    )


@router.get("", response_model=PaginatedResponse[UserListResponse])
async def list_users(
    pagination: PaginationParams = Depends(),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("user:list")),
):
    """List users in the current organization."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        profiles = await client.select(
            "profiles",
            filters={"organization_id": user.organization_id},
            select="id,full_name,role,created_at,email",
            order="created_at.desc",
            limit=pagination.limit,
            offset=pagination.offset,
        )

        # Get total count (simplified - in production, use count endpoint)
        all_profiles = await client.select(
            "profiles",
            filters={"organization_id": user.organization_id},
        )
        total = len(all_profiles)

    # Fetch emails from auth.users if not in profiles table
    user_ids = [p["id"] for p in profiles]
    emails_map = {}
    
    # Check if profiles have email field, if not fetch from auth.users
    if profiles and "email" not in profiles[0]:
        # Fetch emails from Supabase Auth Admin API
        async with httpx.AsyncClient() as http_client:
            for user_id in user_ids:
                try:
                    auth_url = f"{settings.supabase_url}/auth/v1/admin/users/{user_id}"
                    headers = {
                        "apikey": settings.supabase_service_role_key,
                        "Authorization": f"Bearer {settings.supabase_service_role_key}",
                    }
                    response = await http_client.get(auth_url, headers=headers)
                    if response.status_code == 200:
                        auth_user = response.json()
                        emails_map[str(user_id)] = auth_user.get("email")
                except Exception:
                    # If fetching fails, continue without email
                    pass

    users = [
        UserListResponse(
            id=UUID(p["id"]),
            full_name=p.get("full_name"),
            role=p.get("role", "receptionist"),
            email=p.get("email") or emails_map.get(str(p["id"])),
            avatar_url=p.get("avatar_url"),
            created_at=p["created_at"],
        )
        for p in profiles
    ]

    return PaginatedResponse.create(users, total, pagination.page, pagination.page_size)


@router.post("/invite", status_code=status.HTTP_201_CREATED)
async def invite_user(
    data: UserInviteRequest,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("user:invite")),
):
    """
    Invite a user to the organization.

    Uses Supabase Admin API to send invitation email.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    # Use admin client to invite user via Supabase Auth Admin API
    async with httpx.AsyncClient() as http_client:
        invite_url = f"{settings.supabase_url}/auth/v1/admin/users"
        headers = {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "email": data.email,
            "user_metadata": {
                "organization_id": str(user.organization_id),
                "role": data.role,
            },
        }

        response = await http_client.post(invite_url, headers=headers, json=payload)
        if response.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to invite user: {response.text}",
            )

        invite_result = response.json()

    # Update profile with organization_id and role
    async with get_admin_scoped_client() as admin_client:
        await admin_client.update(
            "profiles",
            {"id": invite_result["id"]},
            {
                "organization_id": user.organization_id,
                "role": data.role,
            },
        )

    log_audit(
        user,
        "/users/invite",
        "create",
        "user_invite",
        invite_result.get("id"),
        {"email": data.email, "role": data.role},
    )

    return {"message": "User invited successfully", "user_id": invite_result["id"]}


@router.patch("/{user_id}/role")
async def update_user_role(
    user_id: UUID,
    data: UserRoleUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("user:role:update")),
):
    """Update a user's role."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    # Verify user belongs to same organization
    async with get_user_scoped_client(user.access_token) as client:
        profiles = await client.select(
            "profiles",
            filters={"id": str(user_id), "organization_id": user.organization_id},
        )

    if not profiles:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found in your organization",
        )

    # Get current role before update
    old_role = profiles[0].get("role", "receptionist")

    # Update role
    async with get_user_scoped_client(user.access_token) as client:
        await client.update(
            "profiles",
            {"id": str(user_id)},
            {"role": data.role},
        )

    log_audit(
        user,
        f"/users/{user_id}/role",
        "update",
        "user_role",
        str(user_id),
        {"new_role": data.role},
    )

    # Invalidate users cache
    org_id = str(user.organization_id)
    await invalidate_users_cache(org_id, str(user_id))

    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=org_id,
        event_type="user_role_updated",
        data={
            "user_id": str(user_id),
            "old_role": old_role,
            "new_role": data.role,
            "updated_by": str(user.user_id),
        },
        entity_type="profile",
        entity_id=str(user_id),
    )

    return {"message": "Role updated successfully", "user_id": str(user_id)}


@router.patch("/avatar", status_code=status.HTTP_200_OK)
async def update_user_avatar(
    avatar: UploadFile = File(...),
    user: UserContext = Depends(get_current_user_context),
):
    """
    Update current user's avatar.
    
    Uploads avatar image to S3 and updates the user's profile with the avatar URL.
    Maximum file size: 10MB.
    Supported formats: PNG, JPG, JPEG, SVG, WEBP, GIF.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    # Validate file type
    file_ext = avatar.filename.split('.')[-1].lower() if '.' in avatar.filename else ''
    allowed_extensions = ['png', 'jpg', 'jpeg', 'svg', 'webp', 'gif']
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type. Supported: {', '.join(allowed_extensions).upper()}"
        )
    
    # Read file content
    avatar_content = await avatar.read()
    file_size = len(avatar_content)
    
    # Validate file size (10MB max)
    max_size = 10 * 1024 * 1024  # 10MB
    if file_size > max_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Maximum size: {max_size / 1024 / 1024}MB"
        )
    
    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is empty"
        )
    
    org_id_str = str(user.organization_id)
    user_id_str = str(user.user_id)
    
    # Get current avatar URL before update (for deletion)
    async with get_user_scoped_client(user.access_token) as client:
        current_profiles = await client.select(
            "profiles",
            filters={"id": user_id_str, "organization_id": org_id_str},
        )
    
    old_avatar_url = None
    if current_profiles:
        old_avatar_url = current_profiles[0].get("avatar_url")
    
    # Upload new avatar to S3
    try:
        avatar_url = upload_avatar_to_s3(
            file_content=avatar_content,
            organization_id=org_id_str,
            user_id=user_id_str,
            file_extension=file_ext,
        )
        logger.info(f"✅ Avatar uploaded for user {user_id_str}: {avatar_url}")
    except Exception as upload_error:
        logger.error(f"Failed to upload avatar: {str(upload_error)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload avatar: {str(upload_error)}"
        )
    
    # Update profile with new avatar URL
    try:
        async with get_user_scoped_client(user.access_token) as client:
            updated_profiles = await client.update(
                "profiles",
                {"id": user_id_str, "organization_id": org_id_str},
                {"avatar_url": avatar_url},
            )
        
        if not updated_profiles:
            # If update failed, try to delete the uploaded file
            try:
                delete_avatar_from_s3(avatar_url)
            except Exception:
                pass
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update profile with avatar URL"
            )
    except HTTPException:
        raise
    except Exception as update_error:
        # If profile update failed, try to delete the uploaded file
        try:
            delete_avatar_from_s3(avatar_url)
        except Exception:
            pass
        logger.error(f"Failed to update profile: {str(update_error)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update profile: {str(update_error)}"
        )
    
    # Delete old avatar from S3 if it exists
    if old_avatar_url:
        try:
            delete_avatar_from_s3(old_avatar_url)
            logger.info(f"✅ Deleted old avatar: {old_avatar_url}")
        except Exception as delete_error:
            logger.warning(f"Failed to delete old avatar: {str(delete_error)}. Continuing...", exc_info=True)
            # Continue even if old avatar deletion fails
    
    # Invalidate users cache
    await invalidate_users_cache(org_id_str, user_id_str)

    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=org_id_str,
        event_type="avatar_updated",
        data={
            "user_id": user_id_str,
            "avatar_url": avatar_url,
        },
        entity_type="profile",
        entity_id=user_id_str,
    )
    
    log_audit(
        user,
        "/users/avatar",
        "update",
        "profile",
        user_id_str,
        {"avatar_url": avatar_url},
    )
    
    return {"message": "Avatar updated successfully", "avatar_url": avatar_url}

